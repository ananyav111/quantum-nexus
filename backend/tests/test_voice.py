"""Phase 4 tests: Voice Intelligence, Multilingual EN/HI/KN support, Voice Navigation, RBAC, Confirmation Gates, and Isolation."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import login


def test_voice_status_and_preferences(ciso):
    st = ciso.get("/api/voice/status")
    assert st.status_code == 200
    data = st.json()
    codes = {l["code"] for l in data["languages"]}
    assert codes == {"en", "hi", "kn"}
    assert data["privacy"]["raw_audio_stored"] is False
    assert "browser_web_speech" in data["stt_providers"]
    assert "browser_speech_synthesis" in data["tts_providers"]
    assert "api_key" not in str(data).lower()

    # Persist language + voice toggle
    upd = ciso.put(
        "/api/voice/preferences",
        json={"preferred_language": "hi", "preferred_voice_enabled": False, "preferred_ai_mode": "analyst"},
    )
    assert upd.status_code == 200
    assert upd.json()["preferred_language"] == "hi"
    me = ciso.get("/api/auth/me").json()
    assert me["preferred_language"] == "hi"
    assert me["preferred_voice_enabled"] is False
    assert me["preferred_ai_mode"] == "analyst"

    # Reset back cleanly
    ciso.put("/api/voice/preferences", json={"preferred_language": "en", "preferred_voice_enabled": True})
    assert ciso.put("/api/voice/preferences", json={"preferred_language": "fr"}).status_code == 422


def test_multilingual_voice_queries_and_conversation_continuity(ciso):
    # 1. English RAG Voice query
    r_en = ciso.post(
        "/api/voice/command",
        json={"transcript": "Explain my organisation's quantum readiness.", "language": "en", "mode": "beginner"},
    )
    assert r_en.status_code == 200
    d_en = r_en.json()
    assert d_en["command_type"] == "ai_query"
    assert d_en["language"] == "en"
    assert d_en["channel"] == "voice"
    assert d_en["facts"] and d_en["spoken_text"]
    conv_id = d_en["conversation_id"]

    # 2. Switch to Hindi (Devanagari) in same conversation & verify preserved PQC terms
    r_hi = ciso.post(
        "/api/voice/command",
        json={
            "transcript": "HNDL और RSA जोखिम का क्या मतलब है?",
            "language": "hi",
            "auto_detect": True,
            "mode": "beginner",
            "conversation_id": conv_id,
        },
    )
    assert r_hi.status_code == 200
    d_hi = r_hi.json()
    assert d_hi["language"] == "hi"
    assert d_hi["language_auto_detected"] is True
    assert d_hi["conversation_id"] == conv_id
    assert "HNDL" in d_hi["answer"] and "RSA" in d_hi["answer"]
    assert "सत्यापित तथ्य" in d_hi["answer"] or "हिन्दी सारांश" in d_hi["answer"]

    # 3. Switch to Kannada in same conversation & verify preserved PQC terms
    r_kn = ciso.post(
        "/api/voice/command",
        json={
            "transcript": "ML-KEM ಮತ್ತು HNDL ಅಪಾಯ ಎಂದರೇನು?",
            "language": "kn",
            "auto_detect": True,
            "mode": "beginner",
            "conversation_id": conv_id,
        },
    )
    assert r_kn.status_code == 200
    d_kn = r_kn.json()
    assert d_kn["language"] == "kn"
    assert d_kn["language_auto_detected"] is True
    assert d_kn["conversation_id"] == conv_id
    assert "ML-KEM" in d_kn["answer"] and "HNDL" in d_kn["answer"]
    assert "ಕನ್ನಡ ಸಾರಾಂಶ" in d_kn["answer"]

    # Verify unified conversation history preserves voice channel & language per message
    hist = ciso.get(f"/api/ai/conversations/{conv_id}")
    assert hist.status_code == 200
    msgs = hist.json()["messages"]
    assert len(msgs) == 6
    assert {m["channel"] for m in msgs} == {"voice"}
    assert [m["language"] for m in msgs] == ["en", "en", "hi", "hi", "kn", "kn"]


def test_voice_navigation_rbac_and_sensitive_confirmation(client, ciso):
    # Authorised English navigation
    nav_docs = ciso.post("/api/voice/command", json={"transcript": "Take me to document intelligence", "language": "en"})
    assert nav_docs.status_code == 200
    nd = nav_docs.json()
    assert nd["command_type"] == "navigate"
    assert nd["navigation"]["authorized"] is True
    assert nd["navigation"]["route"] == "/documents"

    # Authorised Hindi & Kannada navigation
    nav_hi = ciso.post("/api/voice/command", json={"transcript": "सप्लायर नेटवर्क मैप खोलो", "language": "hi"})
    assert nav_hi.status_code == 200
    assert nav_hi.json()["navigation"]["route"] == "/network"

    nav_kn = ciso.post("/api/voice/command", json={"transcript": "ನೆಟ್‌ವರ್ಕ್ ನಕ್ಷೆ ತೆರೆಯಿರಿ", "language": "kn"})
    assert nav_kn.status_code == 200
    assert nav_kn.json()["navigation"]["route"] == "/network"

    # Unrecognised navigation
    nav_unk = ciso.post("/api/voice/command", json={"transcript": "Navigate to unknown secret page"})
    assert nav_unk.status_code == 200
    assert nav_unk.json()["command_type"] == "unrecognised_navigation"
    assert nav_unk.json()["recommendations"]

    # Sensitive command NEVER executes without explicit confirmation
    sens = ciso.post("/api/voice/command", json={"transcript": "Delete this report now"})
    assert sens.status_code == 200
    sd = sens.json()
    assert sd["command_type"] == "sensitive_action"
    assert sd["requires_confirmation"] is True
    assert sd["sensitive_action"]["executed"] is False

    # Cancelling confirmation leaves state untouched
    cancel_r = ciso.post(
        "/api/voice/confirm",
        json={"action_type": "delete_item", "summary": "Delete this report now", "confirmed": False},
    )
    assert cancel_r.status_code == 200
    assert cancel_r.json()["executed"] is False

    # RBAC: TPRM manager lacks settings.write and supplier.delete -> nav to /settings denied + delete confirm 403
    with TestClient(app) as tprm:
        login(tprm, "tprm@apexbank.demo")
        denied = tprm.post("/api/voice/command", json={"transcript": "Open organisation settings"})
        assert denied.status_code == 200
        assert denied.json()["command_type"] == "navigate"
        assert denied.json()["navigation"]["authorized"] is False
        assert denied.json()["navigation"]["route"] is None

        # tprm lacks supplier_user portal too
        denied_portal = tprm.post("/api/voice/command", json={"transcript": "Open supplier portal"})
        assert denied_portal.status_code == 200
        assert denied_portal.json()["navigation"]["authorized"] is False

    # RBAC: supplier_user blocked (403) from org voice commands
    with TestClient(app) as sup:
        login(sup, "supplier@secureid.demo")
        assert sup.post("/api/voice/command", json={"transcript": "Open dashboard"}).status_code == 403

    # Tenant isolation: another org cannot continue Apex conversation
    apex_conv_id = nav_docs.json()["conversation_id"]
    reg = client.post("/api/auth/register", json={"name": "Voice Iso", "email": "voiceiso@corp.com", "password": "StrongPassword#2026"})
    assert reg.status_code == 201
    client.post("/api/workspaces/initialize", json={"name": "Voice Iso Aerospace", "industry_key": "aerospace_defence"})
    assert client.post(
        "/api/voice/command",
        json={"transcript": "Explain readiness", "conversation_id": apex_conv_id},
    ).status_code == 404
    assert client.post("/api/voice/command", json={"transcript": "", "language": "en"}).status_code == 422
