"""AI Quantum Security Knowledge Assistant & RAG API (/api/analyst/* + /api/ai/*)."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..engines.rag import sanitize_untrusted_text
from ..models import AiConversation, AiMessage, AiUsageLog, RagDocument
from ..security import Principal, audit, require
from ..serializers import iso
from ..services.ai_orchestrator import VALID_MODES, answer_question, retrieve_kb
from ..services.ai_providers import provider_status
from ..services.knowledge_seed import ensure_knowledge_seeded, ingest_document
from .common import state

router = APIRouter(prefix="/api/analyst", tags=["analyst"])
ai_router = APIRouter(prefix="/api/ai", tags=["ai"])

SUGGESTIONS = [
    "What are the biggest quantum security risks in our organisation?",
    "What information is missing from my organisation?",
    "Which suppliers have not been verified?",
    "Which applications still need cryptographic inventory?",
    "What evidence should I upload?",
    "Which suppliers have the highest risk?",
    "Why is SecureID Systems critical?",
    "What is Harvest Now, Decrypt Later (HNDL) and how does Shor's algorithm affect RSA?",
]


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    mode: str | None = Field(default=None, max_length=20)
    provider: str | None = Field(default=None, max_length=30)
    conversation_id: int | None = None


class PreferenceIn(BaseModel):
    preferred_ai_mode: str = Field(pattern="^(beginner|analyst|executive)$")


class ConversationIn(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=200)
    mode: str = Field(default="beginner", pattern="^(beginner|analyst|executive)$")


class FeedbackIn(BaseModel):
    feedback: str = Field(pattern="^(up|down|)$")


class IngestDocIn(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    publisher: str = Field(default="Organisation Internal Guidance", max_length=160)
    publication_date: str = Field(default="", max_length=40)
    version: str = Field(default="1.0", max_length=60)
    source_url: str = Field(default="", max_length=500)
    domain: str = Field(default="org_guidance", max_length=80)
    content: str = Field(min_length=20, max_length=60000)


# ---------------------------------------------------------------------------
# Legacy /api/analyst compatibility endpoints
# ---------------------------------------------------------------------------
@router.get("/suggestions")
def suggestions(principal: Principal = Depends(require("read"))):
    return SUGGESTIONS


@router.post("/ask")
def ask(body: AskIn, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    mode = body.mode if body.mode in VALID_MODES else (principal.user.preferred_ai_mode or "beginner")
    st = state(db, principal)
    res = answer_question(db, principal, st, body.question, mode=mode, requested_provider=body.provider, feature="analyst_panel")
    audit(db, principal, "analyst.ask", "analyst", "", {"question": body.question[:120], "intent": res["intent"], "mode": mode}, request)
    db.commit()
    return res


# ---------------------------------------------------------------------------
# Phase 3 /api/ai endpoints
# ---------------------------------------------------------------------------
@ai_router.get("/status")
def ai_status(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    kb_count = ensure_knowledge_seeded(db)
    org_kb = db.scalar(select(func.count(RagDocument.id)).where(RagDocument.organisation_id == principal.organisation_id)) or 0
    recent_calls = db.scalar(select(func.count(AiUsageLog.id)).where(AiUsageLog.organisation_id == principal.organisation_id)) or 0
    db.commit()
    status = provider_status()
    status["preferred_ai_mode"] = principal.user.preferred_ai_mode or "beginner"
    status["kb_documents_global"] = kb_count
    status["kb_documents_org"] = org_kb
    status["org_usage_count"] = recent_calls
    status["suggestions"] = SUGGESTIONS
    return status


@ai_router.put("/preferences")
def update_preferences(body: PreferenceIn, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    principal.user.preferred_ai_mode = body.preferred_ai_mode
    audit(db, principal, "ai.preferences", "user", principal.user.id, {"preferred_ai_mode": body.preferred_ai_mode}, request)
    db.commit()
    return {"preferred_ai_mode": principal.user.preferred_ai_mode}


@ai_router.get("/knowledge")
def list_knowledge(q: str | None = Query(default=None), principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    ensure_knowledge_seeded(db)
    db.commit()
    docs = list(
        db.scalars(
            select(RagDocument)
            .where(RagDocument.organisation_id.is_(None) | (RagDocument.organisation_id == principal.organisation_id))
            .order_by(RagDocument.organisation_id.is_not(None), RagDocument.id)
        )
    )
    matches = []
    if q and q.strip():
        matches = [
            {
                "chunk_id": c.chunk_id,
                "document_id": c.document_id,
                "title": c.title,
                "publisher": c.publisher,
                "version": c.version,
                "source_url": c.source_url,
                "section": c.section,
                "content": c.content,
                "score": c.score,
            }
            for c in retrieve_kb(db, principal.organisation_id, q.strip(), top_k=6)
        ]
    return {
        "documents": [
            {
                "id": d.id,
                "doc_key": d.doc_key,
                "scope": "organisation" if d.organisation_id else "authoritative_global",
                "title": d.title,
                "publisher": d.publisher,
                "publication_date": d.publication_date,
                "version": d.version,
                "source_url": d.source_url,
                "domain": d.domain,
                "last_verified_at": d.last_verified_at,
                "ingestion_status": d.ingestion_status,
                "chunk_count": d.chunk_count,
            }
            for d in docs
        ],
        "matches": matches,
    }


@ai_router.post("/knowledge/ingest")
def ingest_knowledge(body: IngestDocIn, request: Request, principal: Principal = Depends(require("evidence.write")), db: Session = Depends(get_db)):
    clean_body = sanitize_untrusted_text(body.content.strip(), max_len=60000)
    slug = re.sub(r"[^a-z0-9]+", "-", body.title.lower()).strip("-")[:60] or "custom-doc"
    doc_key = f"org-{principal.organisation_id}-{slug}-{int(datetime.now(timezone.utc).timestamp())}"
    doc = ingest_document(
        db,
        doc_key=doc_key,
        title=sanitize_untrusted_text(body.title.strip(), 255),
        publisher=sanitize_untrusted_text(body.publisher.strip(), 160),
        publication_date=body.publication_date.strip() or datetime.now(timezone.utc).date().isoformat(),
        version=body.version.strip() or "1.0",
        source_url=body.source_url.strip(),
        domain=body.domain.strip() or "org_guidance",
        last_verified_at=datetime.now(timezone.utc).date().isoformat(),
        sections=[("Ingested Content", clean_body)],
        organisation_id=principal.organisation_id,
    )
    audit(db, principal, "ai.knowledge_ingest", "rag_document", doc.id, {"title": doc.title, "chunks": doc.chunk_count}, request)
    db.commit()
    return {
        "id": doc.id,
        "doc_key": doc.doc_key,
        "title": doc.title,
        "chunk_count": doc.chunk_count,
        "ingestion_status": doc.ingestion_status,
    }


@ai_router.get("/conversations")
def list_conversations(principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(AiConversation)
        .where(AiConversation.organisation_id == principal.organisation_id, AiConversation.user_id == principal.user.id)
        .order_by(desc(AiConversation.updated_at), desc(AiConversation.id))
        .limit(40)
    )
    return [
        {"id": c.id, "title": c.title, "mode": c.mode, "created_at": iso(c.created_at), "updated_at": iso(c.updated_at)}
        for c in rows
    ]


@ai_router.post("/conversations")
def create_conversation(body: ConversationIn, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    conv = AiConversation(
        organisation_id=principal.organisation_id,
        user_id=principal.user.id,
        title=body.title.strip(),
        mode=body.mode,
    )
    db.add(conv)
    db.commit()
    return {"id": conv.id, "title": conv.title, "mode": conv.mode, "created_at": iso(conv.created_at), "updated_at": iso(conv.updated_at)}


def _get_conv(db: Session, principal: Principal, conv_id: int) -> AiConversation:
    conv = db.get(AiConversation, conv_id)
    if not conv or conv.organisation_id != principal.organisation_id or conv.user_id != principal.user.id:
        raise HTTPException(404, "Conversation not found in active workspace.")
    return conv


@ai_router.get("/conversations/{conv_id}")
def get_conversation(conv_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    conv = _get_conv(db, principal, conv_id)
    msgs = db.scalars(
        select(AiMessage)
        .where(AiMessage.conversation_id == conv.id, AiMessage.organisation_id == principal.organisation_id)
        .order_by(AiMessage.id)
    )
    return {
        "id": conv.id,
        "title": conv.title,
        "mode": conv.mode,
        "created_at": iso(conv.created_at),
        "updated_at": iso(conv.updated_at),
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "channel": getattr(m, "channel", "text") or "text",
                "language": getattr(m, "language", "en") or "en",
                "mode": m.mode,
                "provider": m.provider,
                "model": m.model,
                "grounded_data": m.grounded_data,
                "feedback": m.feedback,
                "created_at": iso(m.created_at),
            }
            for m in msgs
        ],
    }


@ai_router.delete("/conversations/{conv_id}")
def delete_conversation(conv_id: int, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    conv = _get_conv(db, principal, conv_id)
    db.delete(conv)
    db.commit()
    return {"deleted": True, "id": conv_id}


def _persist_turn(db: Session, principal: Principal, body: AskIn, mode: str, res: dict) -> tuple[int, int]:
    if body.conversation_id:
        conv = _get_conv(db, principal, body.conversation_id)
    else:
        title = body.question.strip()[:90] + ("…" if len(body.question.strip()) > 90 else "")
        conv = AiConversation(organisation_id=principal.organisation_id, user_id=principal.user.id, title=title, mode=mode)
        db.add(conv)
        db.flush()
    conv.mode = mode
    conv.updated_at = datetime.now(timezone.utc)

    db.add(
        AiMessage(
            conversation_id=conv.id,
            organisation_id=principal.organisation_id,
            role="user",
            content=body.question.strip(),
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
        mode=mode,
        provider=res["provider"],
        model=res["model"],
        grounded_data={
            "intent": res["intent"],
            "facts": res["facts"],
            "assumptions": res["assumptions"],
            "predictions": res.get("predictions", []),
            "optimisation_results": res.get("optimisation_results", []),
            "recommendations": res["recommendations"],
            "missing_info": res["missing_info"],
            "learn_more": res["learn_more"],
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
    return conv.id, a_msg.id


@ai_router.post("/ask")
def ai_ask(body: AskIn, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    mode = body.mode if body.mode in VALID_MODES else (principal.user.preferred_ai_mode or "beginner")
    if body.mode in VALID_MODES:
        principal.user.preferred_ai_mode = mode
    st = state(db, principal)
    res = answer_question(db, principal, st, body.question, mode=mode, requested_provider=body.provider, feature="assistant")
    conv_id, msg_id = _persist_turn(db, principal, body, mode, res)
    audit(db, principal, "ai.ask", "ai_conversation", conv_id, {"intent": res["intent"], "mode": mode, "provider": res["provider"]}, request)
    db.commit()
    return res | {"conversation_id": conv_id, "message_id": msg_id}


@ai_router.post("/ask/stream")
def ai_ask_stream(body: AskIn, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    mode = body.mode if body.mode in VALID_MODES else (principal.user.preferred_ai_mode or "beginner")
    if body.mode in VALID_MODES:
        principal.user.preferred_ai_mode = mode
    st = state(db, principal)
    res = answer_question(db, principal, st, body.question, mode=mode, requested_provider=body.provider, feature="assistant_stream")
    conv_id, msg_id = _persist_turn(db, principal, body, mode, res)
    audit(db, principal, "ai.ask", "ai_conversation", conv_id, {"intent": res["intent"], "mode": mode, "provider": res["provider"]}, request)
    db.commit()
    payload = res | {"conversation_id": conv_id, "message_id": msg_id}

    def event_stream():
        yield f"data: {json.dumps({'type': 'status', 'stage': 'Retrieving workspace records and authoritative PQC standards...'})}\n\n"
        text = payload["answer"]
        step = 180
        for i in range(0, len(text), step):
            yield f"data: {json.dumps({'type': 'chunk', 'text': text[i : i + step]})}\n\n"
        yield f"data: {json.dumps({'type': 'done', 'payload': payload})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@ai_router.post("/messages/{msg_id}/feedback")
def message_feedback(msg_id: int, body: FeedbackIn, request: Request, principal: Principal = Depends(require("read")), db: Session = Depends(get_db)):
    msg = db.get(AiMessage, msg_id)
    if not msg or msg.organisation_id != principal.organisation_id:
        raise HTTPException(404, "Message not found in active workspace.")
    conv = db.get(AiConversation, msg.conversation_id)
    if not conv or conv.user_id != principal.user.id:
        raise HTTPException(404, "Message not found.")
    msg.feedback = body.feedback
    audit(db, principal, "ai.feedback", "ai_message", msg.id, {"feedback": body.feedback}, request)
    db.commit()
    return {"id": msg.id, "feedback": msg.feedback}


__all__ = ["router", "ai_router"]
