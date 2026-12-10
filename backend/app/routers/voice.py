"""Voice Intelligence & Multilingual Voice Navigation API (/api/voice/*)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AiConversation, AiMessage
from ..security import Principal, audit, has_permission, require
from ..services.ai_orchestrator import VALID_MODES
from ..services.voice_service import SUPPORTED_LANGUAGES, process_voice_command, voice_capabilities
from .common import state

router = APIRouter(prefix="/api/voice", tags=["voice"])


class VoicePreferencesIn(BaseModel):
    preferred_language: str | None = Field(default=None, pattern="^(en|hi|kn)$")
    preferred_voice_enabled: bool | None = None
    preferred_ai_mode: str | None = Field(default=None, pattern="^(beginner|analyst|executive)$")


class VoiceCommandIn(BaseModel):
    transcript: str = Field(min_length=1, max_length=1000)
    language: str = Field(default="en", pattern="^(en|hi|kn)$")
    auto_detect: bool = True
    mode: str | None = Field(default=None, pattern="^(beginner|analyst|executive)$")
    conversation_id: int | None = None
    channel: str = Field(default="voice", pattern="^(voice|text)$")
    provider: str | None = Field(default=None, max_length=30)


class VoiceConfirmIn(BaseModel):
    action_type: str = Field(min_length=2, max_length=60)
    summary: str = Field(min_length=2, max_length=240)
    confirmed: bool


@router.get("/status")
def voice_status(principal: Principal = Depends(require("read"))):
    return voice_capabilities(principal)


@router.put("/preferences")
def update_voice_preferences(
    body: VoicePreferencesIn,
    request: Request,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    if body.preferred_language in SUPPORTED_LANGUAGES:
        principal.user.preferred_language = body.preferred_language
    if body.preferred_voice_enabled is not None:
        principal.user.preferred_voice_enabled = body.preferred_voice_enabled
    if body.preferred_ai_mode in VALID_MODES:
        principal.user.preferred_ai_mode = body.preferred_ai_mode
    audit(
        db,
        principal,
        "voice.preferences",
        "user",
        principal.user.id,
        body.model_dump(exclude_none=True),
        request,
    )
    db.commit()
    return {
        "preferred_language": principal.user.preferred_language,
        "preferred_voice_enabled": principal.user.preferred_voice_enabled,
        "preferred_ai_mode": principal.user.preferred_ai_mode,
    }


def _get_conv(db: Session, principal: Principal, conv_id: int) -> AiConversation:
    conv = db.get(AiConversation, conv_id)
    if not conv or conv.organisation_id != principal.organisation_id or conv.user_id != principal.user.id:
        raise HTTPException(404, "Conversation not found in active workspace.")
    return conv


@router.post("/command")
def voice_command(
    body: VoiceCommandIn,
    request: Request,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    mode = body.mode if body.mode in VALID_MODES else (principal.user.preferred_ai_mode or "beginner")
    if body.mode in VALID_MODES:
        principal.user.preferred_ai_mode = mode
    principal.user.preferred_language = body.language

    st = state(db, principal)
    res = process_voice_command(
        db,
        principal,
        st,
        body.transcript,
        selected_language=body.language,
        auto_detect=body.auto_detect,
        mode=mode,
        requested_provider=body.provider,
    )

    if body.conversation_id:
        conv = _get_conv(db, principal, body.conversation_id)
    else:
        title = body.transcript.strip()[:90] + ("…" if len(body.transcript.strip()) > 90 else "")
        conv = AiConversation(organisation_id=principal.organisation_id, user_id=principal.user.id, title=title, mode=mode)
        db.add(conv)
        db.flush()
    conv.mode = mode
    conv.updated_at = datetime.now(timezone.utc)

    lang = res["language"]
    db.add(
        AiMessage(
            conversation_id=conv.id,
            organisation_id=principal.organisation_id,
            role="user",
            content=body.transcript.strip(),
            channel=body.channel,
            language=lang,
            mode=mode,
            provider="user",
            model="user",
            grounded_data={},
        )
    )
    a_msg = AiMessage(
        conversation_id=conv.id,
        organisation_id=principal.organisation_id,
        role="assistant",
        content=res["answer"],
        channel=body.channel,
        language=lang,
        mode=mode,
        provider=res["provider"],
        model=res["model"],
        grounded_data={
            "intent": res["intent"],
            "command_type": res["command_type"],
            "navigation": res["navigation"],
            "sensitive_action": res.get("sensitive_action"),
            "requires_confirmation": res["requires_confirmation"],
            "facts": res["facts"],
            "assumptions": res["assumptions"],
            "recommendations": res["recommendations"],
            "missing_info": res["missing_info"],
            "citations": res["citations"],
            "references": res["references"],
            "proposed_actions": res["proposed_actions"],
            "used_fallback": res["used_fallback"],
            "fallback_reason": res["fallback_reason"],
            "notice": res["notice"],
        },
    )
    db.add(a_msg)
    db.flush()

    audit_action = "voice.nav_denied" if res["intent"] == "navigate_denied" else f"voice.{res['command_type']}"
    audit(
        db,
        principal,
        audit_action,
        "ai_conversation",
        conv.id,
        {"language": lang, "command_type": res["command_type"], "intent": res["intent"]},
        request,
    )
    db.commit()
    return res | {"conversation_id": conv.id, "message_id": a_msg.id, "channel": body.channel}


@router.post("/confirm")
def confirm_sensitive_command(
    body: VoiceConfirmIn,
    request: Request,
    principal: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    if not body.confirmed:
        audit(db, principal, "voice.sensitive_cancelled", "voice", "", {"summary": body.summary}, request)
        db.commit()
        return {"confirmed": False, "executed": False, "message": "Sensitive action cancelled."}

    perm_map = {
        "delete_item": "supplier.delete",
        "reset_config": "settings.write",
        "approve_action": "plan.approve",
    }
    needed = perm_map.get(body.action_type, "settings.write")
    if not has_permission(principal.role, needed):
        audit(db, principal, "voice.sensitive_denied", "voice", "", {"action_type": body.action_type, "needed": needed}, request)
        db.commit()
        raise HTTPException(403, f"Role '{principal.role}' lacks permission '{needed}' for this action.")

    audit(
        db,
        principal,
        "voice.sensitive_confirmed",
        "voice",
        "",
        {"action_type": body.action_type, "summary": body.summary},
        request,
    )
    db.commit()
    return {
        "confirmed": True,
        "executed": True,
        "message": f"Confirmed '{body.summary}'. Use the specific workspace control if selecting an exact target record.",
    }
