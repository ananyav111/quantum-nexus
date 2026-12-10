"""Provider-independent AI abstraction supporting OpenAI, Anthropic, Google Gemini, Local OpenAI-compatible, and Deterministic fallback."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Protocol

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AiUsageLog

log = logging.getLogger("quantum_nexus.ai")


@dataclass
class AIResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    used_fallback: bool = False
    fallback_reason: str = ""


class AIProvider(Protocol):
    name: str
    model: str

    def generate(self, system: str, prompt: str, timeout: int) -> AIResponse: ...


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str, model: str, endpoint: str = "https://api.openai.com/v1/chat/completions") -> None:
        self.api_key = api_key
        self.model = model
        self.endpoint = endpoint

    def generate(self, system: str, prompt: str, timeout: int) -> AIResponse:
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"} if self.api_key else {"Content-Type": "application/json"}
        resp = httpx.post(
            self.endpoint,
            headers=headers,
            json={
                "model": self.model,
                "temperature": 0.1,
                "max_tokens": 900,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        return AIResponse(
            text=text.strip(),
            provider=self.name,
            model=self.model,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )


class LocalOpenAIProvider(OpenAIProvider):
    name = "local"


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def generate(self, system: str, prompt: str, timeout: int) -> AIResponse:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": self.model, "max_tokens": 900, "system": system, "messages": [{"role": "user", "content": prompt}]},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        text = "".join(b.get("text", "") for b in data.get("content", []))
        usage = data.get("usage") or {}
        return AIResponse(
            text=text.strip(),
            provider=self.name,
            model=self.model,
            prompt_tokens=int(usage.get("input_tokens", 0)),
            completion_tokens=int(usage.get("output_tokens", 0)),
        )


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def generate(self, system: str, prompt: str, timeout: int) -> AIResponse:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        resp = httpx.post(
            url,
            headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
            json={
                "system_instruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.1, "maxOutputTokens": 900},
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        cands = data.get("candidates") or []
        parts = (cands[0].get("content") or {}).get("parts") or [] if cands else []
        text = "".join(p.get("text", "") for p in parts)
        meta = data.get("usageMetadata") or {}
        return AIResponse(
            text=text.strip(),
            provider=self.name,
            model=self.model,
            prompt_tokens=int(meta.get("promptTokenCount", 0)),
            completion_tokens=int(meta.get("candidatesTokenCount", 0)),
        )


def provider_status() -> dict:
    s = get_settings()
    configured = {
        "gemini": bool(s.gemini_api_key.strip()),
        "openai": bool(s.openai_api_key.strip()),
        "anthropic": bool(s.anthropic_api_key.strip()),
        "local": bool(s.local_llm_endpoint.strip()),
    }
    active = resolve_provider_name(None)
    return {
        "configured_preference": s.ai_provider,
        "active_provider": active,
        "external_llm_available": active != "deterministic",
        "providers": {
            "deterministic": {"available": True, "model": "grounded-rag-v1", "label": "Deterministic Grounded RAG"},
            "gemini": {"available": configured["gemini"], "model": s.gemini_model, "label": "Google Gemini"},
            "openai": {"available": configured["openai"], "model": s.openai_model, "label": "OpenAI"},
            "anthropic": {"available": configured["anthropic"], "model": s.anthropic_model, "label": "Anthropic Claude"},
            "local": {"available": configured["local"], "model": s.local_llm_model, "label": "Local OpenAI-Compatible"},
        },
        "notice": (
            "No external LLM API key is configured. Running in Deterministic Grounded RAG mode using verified workspace records and authoritative PQC sources."
            if active == "deterministic"
            else f"External synthesis active via {active} over grounded RAG context."
        ),
    }


def resolve_provider_name(requested: str | None = None) -> str:
    s = get_settings()
    choice = (requested or s.ai_provider or "auto").strip().lower()
    if choice == "deterministic":
        return "deterministic"
    if choice == "gemini" and s.gemini_api_key.strip():
        return "gemini"
    if choice == "openai" and s.openai_api_key.strip():
        return "openai"
    if choice == "anthropic" and s.anthropic_api_key.strip():
        return "anthropic"
    if choice == "local" and s.local_llm_endpoint.strip():
        return "local"
    if choice == "auto":
        if s.gemini_api_key.strip():
            return "gemini"
        if s.openai_api_key.strip():
            return "openai"
        if s.anthropic_api_key.strip():
            return "anthropic"
        if s.local_llm_endpoint.strip():
            return "local"
    return "deterministic"


def _build_provider(name: str) -> AIProvider | None:
    s = get_settings()
    if name == "gemini" and s.gemini_api_key.strip():
        return GeminiProvider(s.gemini_api_key.strip(), s.gemini_model)
    if name == "openai" and s.openai_api_key.strip():
        return OpenAIProvider(s.openai_api_key.strip(), s.openai_model)
    if name == "anthropic" and s.anthropic_api_key.strip():
        return AnthropicProvider(s.anthropic_api_key.strip(), s.anthropic_model)
    if name == "local" and s.local_llm_endpoint.strip():
        return LocalOpenAIProvider("", s.local_llm_model, s.local_llm_endpoint.strip())
    return None


def synthesise_with_fallback(
    *,
    db: Session | None,
    org_id: int | None,
    user_id: int | None,
    feature: str,
    system: str,
    prompt: str,
    deterministic_text: str,
    requested_provider: str | None = None,
) -> AIResponse:
    s = get_settings()
    pname = resolve_provider_name(requested_provider)
    provider = _build_provider(pname)
    if provider is None:
        res = AIResponse(text=deterministic_text, provider="deterministic", model="grounded-rag-v1")
        _log_usage(db, org_id, user_id, res, feature, "ok", "")
        return res

    last_err = ""
    t0 = time.monotonic()
    for attempt in range(max(1, s.ai_max_retries + 1)):
        try:
            res = provider.generate(system, prompt, s.ai_timeout_seconds)
            res.latency_ms = int((time.monotonic() - t0) * 1000)
            if not res.text:
                raise ValueError("Empty response from AI provider")
            _log_usage(db, org_id, user_id, res, feature, "ok", "")
            return res
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            last_err = f"{type(exc).__name__}: {str(exc)[:180]}"
            log.warning("AI provider %s failed (attempt %d): %s", pname, attempt + 1, last_err)
            if attempt < s.ai_max_retries:
                time.sleep(0.4 * (attempt + 1))

    latency = int((time.monotonic() - t0) * 1000)
    fallback = AIResponse(
        text=deterministic_text,
        provider="deterministic",
        model="grounded-rag-v1",
        latency_ms=latency,
        used_fallback=True,
        fallback_reason=f"Provider '{pname}' unavailable ({last_err}); served deterministic grounded response.",
    )
    _log_usage(db, org_id, user_id, AIResponse(text="", provider=pname, model=provider.model, latency_ms=latency), feature, "fallback", last_err)
    return fallback


def _log_usage(db: Session | None, org_id: int | None, user_id: int | None, res: AIResponse, feature: str, status: str, err: str) -> None:
    if db is None:
        return
    db.add(
        AiUsageLog(
            organisation_id=org_id,
            user_id=user_id,
            provider=res.provider,
            model=res.model,
            feature=feature,
            prompt_tokens=res.prompt_tokens,
            completion_tokens=res.completion_tokens,
            latency_ms=res.latency_ms,
            status=status,
            error=err[:300],
        )
    )
