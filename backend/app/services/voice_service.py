"""Multilingual Voice Intelligence service: language detection, authorised route navigation, sensitive command guards, and grounded RAG synthesis."""
from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy.orm import Session

from ..engines.rag import sanitize_untrusted_text
from ..security import Principal, has_permission
from ..services.ai_orchestrator import VALID_MODES, answer_question
from ..services.ai_providers import provider_status, synthesise_with_fallback

SUPPORTED_LANGUAGES: dict[str, dict[str, Any]] = {
    "en": {
        "code": "en",
        "label": "English",
        "native_label": "English",
        "bcp47": "en-US",
        "tts_lang": "en-US",
        "description": "Full English speech recognition, AI synthesis, and voice output.",
    },
    "hi": {
        "code": "hi",
        "label": "Hindi",
        "native_label": "हिन्दी",
        "bcp47": "hi-IN",
        "tts_lang": "hi-IN",
        "description": "Hindi speech recognition and responses preserving technical PQC terms (RSA, ECC, ML-KEM, ML-DSA, HNDL, TLS).",
    },
    "kn": {
        "code": "kn",
        "label": "Kannada",
        "native_label": "ಕನ್ನಡ",
        "bcp47": "kn-IN",
        "tts_lang": "kn-IN",
        "description": "Kannada speech recognition and responses preserving technical PQC terms (RSA, ECC, ML-KEM, ML-DSA, HNDL, TLS).",
    },
}

PRESERVED_TERMS = ("RSA", "ECC", "ECDSA", "ECDH", "ML-KEM", "ML-DSA", "SLH-DSA", "PQC", "HNDL", "TLS", "NIST FIPS 203", "NIST FIPS 204", "NIST FIPS 205", "CBOM", "X.509")

ROUTE_REGISTRY: list[dict[str, Any]] = [
    {
        "key": "overview",
        "route": "/",
        "label": {"en": "Overview Dashboard", "hi": "ओवरव्यू डैशबोर्ड", "kn": "ಮುಖಪುಟ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್"},
        "permission": "read",
        "keywords": ["dashboard", "overview", "home", "main page", "डैशबोर्ड", "ओवरव्यू", "मुख्य पृष्ठ", "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್", "ಮುಖಪುಟ"],
    },
    {
        "key": "suppliers",
        "route": "/suppliers",
        "label": {"en": "Partner Readiness", "hi": "पार्टनर तैयारी (Suppliers)", "kn": "ಪಾಲುದಾರರ ಸಿದ್ಧತೆ (Suppliers)"},
        "permission": "read",
        "keywords": ["partner readiness", "critical suppliers", "suppliers page", "vendors", "suppliers", "सप्लायर", "पार्टनर", "आपूर्तिकर्ता", "ಪೂರೈಕೆದಾರ", "ಪಾಲುದಾರ"],
    },
    {
        "key": "reports",
        "route": "/evidence?tab=reports",
        "label": {"en": "Evidence & AI Reports", "hi": "एविडेंस और AI रिपोर्ट्स", "kn": "ಸಾಕ್ಷ್ಯ ಮತ್ತು AI ವರದಿಗಳು"},
        "permission": "read",
        "keywords": ["evidence reports", "latest evidence reports", "reports", "ai reports", "रिपोर्ट", "ಎಐ ವರದಿ", "ವರದಿ"],
    },
    {
        "key": "evidence",
        "route": "/evidence",
        "label": {"en": "Evidence & Discovery", "hi": "एविडेंस और डिस्कवरी", "kn": "ಸಾಕ್ಷ್ಯ ಮತ್ತು ಅನ್ವೇಷಣೆ"},
        "permission": "read",
        "keywords": ["evidence discovery", "evidence", "attestations", "crypto inventory", "सबूत", "प्रमाण", "ಸಾಕ್ಷ್ಯ"],
    },
    {
        "key": "onboarding",
        "route": "/onboarding",
        "label": {"en": "Guided 7-Step Onboarding", "hi": "गाइडेड ऑनबोर्डिंग", "kn": "ಮಾರ್ಗದರ್ಶಿ ಆನ್‌ಬೋರ್ಡಿಂಗ್"},
        "permission": "read",
        "keywords": ["guided onboarding", "onboarding", "setup wizard", "ऑनबोर्डिंग", "ಆನ್‌ಬೋರ್ಡಿಂಗ್"],
    },
    {
        "key": "discovery",
        "route": "/discovery",
        "label": {"en": "Smart Supplier & Crypto Discovery", "hi": "स्मार्ट डिस्कवरी", "kn": "ಸ್ಮಾರ್ಟ್ ಡಿಸ್ಕವರಿ"},
        "permission": "read",
        "keywords": ["smart discovery", "supplier discovery", "crypto discovery", "discovery center", "डिस्कवरी", "ಡಿಸ್ಕವರಿ"],
    },
    {
        "key": "documents",
        "route": "/documents",
        "label": {"en": "Document Intelligence", "hi": "डॉक्यूमेंट इंटेलिजेंस", "kn": "ದಾಖಲೆ ಬುದ್ಧಿಮತ್ತೆ"},
        "permission": "read",
        "keywords": ["document intelligence", "documents", "upload document", "cbom upload", "दस्तावेज़", "डॉक्यूमेंट", "ದಾಖಲೆ"],
    },
    {
        "key": "confidence",
        "route": "/confidence",
        "label": {"en": "Confidence Assessment", "hi": "विश्वास मूल्यांकन", "kn": "ನಂಬಿಕೆ ಮೌಲ್ಯಮಾಪನ"},
        "permission": "read",
        "keywords": ["confidence assessment", "confidence", "trust score", "भरोसा", "विश्वास", "ನಂಬಿಕೆ"],
    },
    {
        "key": "record_lifetime",
        "route": "/record-lifetime",
        "label": {"en": "Record Lifetime (HNDL)", "hi": "रिकॉर्ड अवधि (HNDL)", "kn": "ದಾಖಲೆ ಅವಧಿ (HNDL)"},
        "permission": "read",
        "keywords": ["record lifetime", "lifetime", "mosca", "रिकॉर्ड अवधि", "ದಾಖಲೆ ಅವಧಿ"],
    },
    {
        "key": "twin",
        "route": "/twin",
        "label": {"en": "Quantum Readiness Digital Twin", "hi": "डिजिटल ट्विन", "kn": "ಡಿಜಿಟಲ್ ಟ್ವಿನ್"},
        "permission": "read",
        "keywords": ["digital twin", "ecosystem twin", "readiness twin", "डिजिटल ट्विन", "ಡಿಜಿಟಲ್ ಟ್ವಿನ್"],
    },
    {
        "key": "predictive",
        "route": "/predictive",
        "label": {"en": "Predictive Intelligence & Early Warnings", "hi": "पूर्वानुमान और प्रारंभिक चेतावनी", "kn": "ಮುನ್ಸೂಚನೆ ಮತ್ತು ಮುನ್ನೆಚ್ಚರಿಕೆ"},
        "permission": "read",
        "keywords": ["early warning", "early warnings", "predictive", "predictive intelligence", "risk forecast", "risk propagation", "प्रारंभिक चेतावनी", "ಮುನ್ನೆಚ್ಚರಿಕೆ"],
    },
    {
        "key": "network",
        "route": "/network",
        "label": {"en": "Supplier Network Map", "hi": "सप्लायर नेटवर्क मैप", "kn": "ಪೂರೈಕೆದಾರ ನೆಟ್‌ವರ್ಕ್ ನಕ್ಷೆ"},
        "permission": "read",
        "keywords": ["supplier network map", "network map", "network view", "supplier graph", "blast radius", "नेटवर्क मैप", "सप्लायर नेटवर्क", "ನೆಟ್‌ವರ್ಕ್ ನಕ್ಷೆ", "ಜಾಲ"],
    },
    {
        "key": "risk",
        "route": "/risk",
        "label": {"en": "Risk Ranking", "hi": "रिस्क रैंकिंग", "kn": "ಅಪಾಯ ಶ್ರೇಣೀಕರಣ"},
        "permission": "read",
        "keywords": ["supplier risk", "risk ranking", "risk page", "रिस्क रैंकिंग", "जोखिम", "ಅಪಾಯ"],
    },
    {
        "key": "copilot",
        "route": "/copilot",
        "label": {"en": "AI Migration Copilot", "hi": "AI माइग्रेशन कोपायलट", "kn": "AI ಮೈಗ್ರೇಷನ್ ಕೋಪೈಲಟ್"},
        "permission": "read",
        "keywords": ["migration copilot", "copilot", "highs", "optimiser", "optimizer", "command centre", "कोपायलट", "ಕೋಪೈಲಟ್"],
    },
    {
        "key": "budget",
        "route": "/budget",
        "label": {"en": "Migration Budget Simulator", "hi": "माइग्रेशन बजट सिमुलेटर", "kn": "ಮೈಗ್ರೇಷನ್ ಬಜೆಟ್ ಸಿಮ್ಯುಲೇಟರ್"},
        "permission": "read",
        "keywords": ["budget simulator", "migration budget", "budget scenario", "बजट", "ಬಜೆಟ್"],
    },
    {
        "key": "upgrade_priorities",
        "route": "/upgrade-priorities",
        "label": {"en": "Migration Priorities", "hi": "माइग्रेशन प्राथमिकताएं", "kn": "ಮೈಗ್ರೇಷನ್ ಆದ್ಯತೆಗಳು"},
        "permission": "read",
        "keywords": ["migration priorities", "upgrade priorities", "migration roadmap", "roadmap", "अपग्रेड प्राथमिकता", "माइग्रेशन", "ಮೈಗ್ರೇಷನ್"],
    },
    {
        "key": "financial",
        "route": "/financial",
        "label": {"en": "Financial Exposure", "hi": "वित्तीय जोखिम", "kn": "ಆರ್ಥಿಕ ಅಪಾಯ"},
        "permission": "read",
        "keywords": ["financial exposure", "financial", "budget simulator", "cost impact", "वित्तीय जोखिम", "लागत", "ಆರ್ಥಿಕ ಅಪಾಯ"],
    },
    {
        "key": "simulator",
        "route": "/simulator",
        "label": {"en": "What-If Simulator", "hi": "व्हाट-इफ सिमुलेटर", "kn": "ವಾಟ್-ಇಫ್ ಸಿಮ್ಯುಲೇಟರ್"},
        "permission": "read",
        "keywords": ["what if simulator", "what-if", "simulator", "scenario", "सिमुलेटर", "ಸಿಮ್ಯುಲೇಟರ್"],
    },
    {
        "key": "drift",
        "route": "/drift",
        "label": {"en": "Drift & Risk Monitoring", "hi": "जोखिम मॉनिटरिंग", "kn": "ಅಪಾಯ ನಿಗಾ"},
        "permission": "read",
        "keywords": ["risk monitoring", "drift monitoring", "monitoring", "alerts", "मॉनिटरिंग", "अलर्ट", "ನಿಗಾ"],
    },
    {
        "key": "assistant",
        "route": "/assistant",
        "label": {"en": "AI Knowledge Assistant", "hi": "AI ज्ञान असिस्टेंट", "kn": "AI ಜ್ಞಾನ ಸಹಾಯಕ"},
        "permission": "read",
        "keywords": ["ai assistant", "knowledge assistant", "knowledge base", "assistant", "एआई असिस्टेंट", "ಎಐ ಸಹಾಯಕ"],
    },
    {
        "key": "voice",
        "route": "/voice",
        "label": {"en": "Voice Intelligence Workspace", "hi": "वॉइस इंटेलिजेंस", "kn": "ಧ್ವನಿ ಬುದ್ಧಿಮತ್ತೆ"},
        "permission": "read",
        "keywords": ["voice assistant", "voice workspace", "voice page", "वॉइस असिस्टेंट", "ಧ್ವನಿ ಸಹಾಯಕ"],
    },
    {
        "key": "settings",
        "route": "/settings",
        "label": {"en": "Organisation Settings & Governance", "hi": "सेटिंग्स और गवर्नेंस", "kn": "ಸಂಸ್ಥೆಯ ಸೆಟ್ಟಿಂಗ್ಸ್"},
        "permission": "settings.write",
        "keywords": ["organisation settings", "organization settings", "admin settings", "settings", "model weights", "सेटिंग्स", "ಸೆಟ್ಟಿಂಗ್ಸ್"],
    },
    {
        "key": "portal",
        "route": "/portal",
        "label": {"en": "Supplier Portal", "hi": "सप्लायर पोर्टल", "kn": "ಪೂರೈಕೆದಾರ ಪೋರ್ಟಲ್"},
        "permission": "portal",
        "keywords": ["supplier portal", "portal", "पोर्टल", "ಪೋರ್ಟಲ್"],
    },
    {
        "key": "decisions",
        "route": "/decisions",
        "label": {"en": "Enterprise Decision Centre", "hi": "निर्णय केंद्र", "kn": "ನಿರ್ಧಾರ ಕೇಂದ್ರ"},
        "permission": "read",
        "keywords": ["decision centre", "decision center", "executive decisions", "decisions", "निर्णय", "ನಿರ್ಧಾರ"],
    },
    {
        "key": "scorecard",
        "route": "/scorecard",
        "label": {"en": "Quantum Readiness Scorecard", "hi": "रेडीनेस स्कोरकार्ड", "kn": "ಸಿದ್ಧತೆ ಸ್ಕೋರ್‌ಕಾರ್ಡ್"},
        "permission": "read",
        "keywords": ["readiness scorecard", "scorecard", "readiness score", "स्कोरकार्ड", "ಸ್ಕೋರ್‌ಕಾರ್ಡ್"],
    },
    {
        "key": "compliance",
        "route": "/compliance",
        "label": {"en": "Compliance Intelligence", "hi": "अनुपालन इंटेलिजेंस", "kn": "ಅನುಸರಣೆ ಬುದ್ಧಿಮತ್ತೆ"},
        "permission": "read",
        "keywords": ["compliance intelligence", "compliance gaps", "compliance", "अनुपालन", "ಅನುಸರಣೆ"],
    },
    {
        "key": "certificates",
        "route": "/certificates",
        "label": {"en": "Certificate & Key Watchboard", "hi": "सर्टिफिकेट वॉचबोर्ड", "kn": "ಪ್ರಮಾಣಪತ್ರ ವಾಚ್‌ಬೋರ್ಡ್"},
        "permission": "read",
        "keywords": ["certificate watchboard", "certificate expiry", "certificates", "watchboard", "सर्टिफिकेट", "ಪ್ರಮಾಣಪತ್ರ"],
    },
    {
        "key": "concentration",
        "route": "/concentration",
        "label": {"en": "Concentration & SPOF Heatboard", "hi": "कंसंट्रेशन हीटबोर्ड", "kn": "ಕೇಂದ್ರೀಕರಣ ಹೀಟ್‌ಬೋರ್ಡ್"},
        "permission": "read",
        "keywords": ["concentration heatboard", "single points of failure", "spof", "heatboard", "कंसंट्रेशन", "ಕೇಂದ್ರೀಕರಣ"],
    },
    {
        "key": "slas",
        "route": "/slas",
        "label": {"en": "Remediation SLA Tracker", "hi": "SLA ट्रैकर", "kn": "SLA ಟ್ರ್ಯಾಕರ್"},
        "permission": "read",
        "keywords": ["sla tracker", "remediation sla", "overdue slas", "slas", "ट्रैकर", "ಟ್ರ್ಯಾಕರ್"],
    },
    {
        "key": "procurement",
        "route": "/procurement",
        "label": {"en": "PQC Procurement Clauses", "hi": "प्रोक्योरमेंट क्लॉज़", "kn": "ಖರೀದಿ ಷರತ್ತುಗಳು"},
        "permission": "read",
        "keywords": ["procurement clause", "contract clauses", "procurement", "अनुबंध", "ಖರೀದಿ"],
    },
    {
        "key": "collaboration",
        "route": "/collaboration",
        "label": {"en": "Supplier Collaboration", "hi": "सप्लायर सहयोग", "kn": "ಪೂರೈಕೆದಾರ ಸಹಯೋಗ"},
        "permission": "read",
        "keywords": ["supplier collaboration", "collaboration", "सहयोग", "ಸಹಯೋಗ"],
    },
    {
        "key": "attestations",
        "route": "/attestations",
        "label": {"en": "Privacy-Preserving Attestations", "hi": "अटेस्टेशन", "kn": "ದೃಢೀಕರಣಗಳು"},
        "permission": "read",
        "keywords": ["attestation ledger", "attestations", "अटेस्टेशन", "ದೃಢೀಕರಣ"],
    },
    {
        "key": "knowledge",
        "route": "/knowledge",
        "label": {"en": "Quantum Knowledge Centre", "hi": "ज्ञान केंद्र", "kn": "ಜ್ಞಾನ ಕೇಂದ್ರ"},
        "permission": "read",
        "keywords": ["knowledge centre", "knowledge center", "glossary", "ज्ञान केंद्र", "ಜ್ಞಾನ ಕೇಂದ್ರ"],
    },
    {
        "key": "alternative_suppliers",
        "route": "/alternative-suppliers",
        "label": {"en": "Alternative Supplier Intelligence", "hi": "वैकल्पिक सप्लायर", "kn": "ಪರ್ಯಾಯ ಪೂರೈಕೆದಾರರು"},
        "permission": "read",
        "keywords": ["alternative suppliers", "vendor comparison", "compare suppliers", "वैकल्पिक", "ಪರ್ಯಾಯ"],
    },
    {
        "key": "audit_trail",
        "route": "/audit",
        "label": {"en": "Enterprise Audit Trail", "hi": "ऑडिट ट्रेल", "kn": "ಆಡಿಟ್ ಟ್ರೇಲ್"},
        "permission": "audit.read",
        "keywords": ["audit trail", "audit log", "audit explorer", "ऑडिट", "ಆಡಿಟ್"],
    },
    {
        "key": "webhooks",
        "route": "/webhooks",
        "label": {"en": "Alert & Webhook Connectors", "hi": "वेबहुक कनेक्टर", "kn": "ವೆಬ್‌ಹುಕ್ ಕನೆಕ್ಟರ್"},
        "permission": "settings.write",
        "keywords": ["webhook", "webhooks", "alert connectors", "वेबहुक", "ವೆಬ್‌ಹುಕ್"],
    },
]

VOICE_SUGGESTIONS: dict[str, list[str]] = {
    "en": [
        "Explain my organisation's quantum readiness.",
        "Summarise the highest-risk suppliers.",
        "What does HNDL mean?",
        "Open the supplier network map.",
        "Take me to document intelligence.",
        "Show migration priorities.",
    ],
    "hi": [
        "मेरे संगठन की क्वांटम तैयारी (quantum readiness) समझाएं।",
        "सबसे अधिक जोखिम वाले सप्लायर्स कौन हैं?",
        "HNDL और RSA जोखिम का क्या मतलब है?",
        "सप्लायर नेटवर्क मैप खोलो।",
        "डॉक्यूमेंट इंटेलिजेंस पर ले चलें।",
    ],
    "kn": [
        "ನಮ್ಮ ಸಂಸ್ಥೆಯ ಕ್ವಾಂಟಮ್ ಸಿದ್ಧತೆಯನ್ನು (quantum readiness) ವಿವರಿಸಿ.",
        "ಅತಿ ಹೆಚ್ಚು ಅಪಾಯವಿರುವ ಪೂರೈಕೆದಾರರು ಯಾರು?",
        "HNDL ಮತ್ತು RSA ಅಪಾಯ ಎಂದರೇನು?",
        "ನೆಟ್‌ವರ್ಕ್ ನಕ್ಷೆ ತೆರೆಯಿರಿ.",
        "ದಾಖಲೆ ಬುದ್ಧಿಮತ್ತೆ ತೆರೆಯಿರಿ.",
    ],
}

NAV_TRIGGERS = re.compile(
    r"(?:\b(?:open|go to|take me to|navigate to|show me|show|switch to|launch|visit)\b|खोलो|खोलें|दिखाओ|दिखाएं|जाओ|ले चलें|ತೆರೆಯಿರಿ|ತೋರಿಸಿ|ಹೋಗಿ)",
    re.I,
)

SENSITIVE_PATTERNS = [
    ("delete_item", re.compile(r"(?:\b(?:delete|remove|purge|destroy|erase|drop)\b|डिलीट|हटाएं|हटाओ|मिटाएं|ಅಳಿಸಿ|ತೆಗೆದುಹಾಕಿ)", re.I)),
    ("reset_config", re.compile(r"(?:\b(?:reset|wipe|revoke)\b|रीसेट|रद्द करें|ಮರುಹೊಂದಿಸಿ)", re.I)),
    ("approve_action", re.compile(r"(?:\b(?:approve|execute migration|submit final)\b|स्वीकृत|अप्रूव|ಅನುಮೋದಿಸಿ)", re.I)),
]

CONCEPT_GLOSS_HI = [
    ("ml-kem", "ML-KEM (NIST FIPS 203) एक क्वांटम-सुरक्षित key encapsulation मानक है जो नेटवर्क पर सुरक्षित एन्क्रिप्शन कुंजियाँ साझा करने के लिए उपयोग किया जाता है।"),
    ("ml-dsa", "ML-DSA (NIST FIPS 204) एक पोस्ट-क्वांटम डिजिटल सिग्नेचर मानक है जो सॉफ़्टवेयर, प्रमाणपत्रों और सप्लायर अटेस्टेशन की प्रामाणिकता सिद्ध करता है।"),
    ("slh-dsa", "SLH-DSA (NIST FIPS 205) दीर्घकालिक रूट ट्रस्ट एंकर के लिए हैश-आधारित बैकअप सिग्नेचर मानक है।"),
    ("hndl", "HNDL (Harvest Now, Decrypt Later) का अर्थ है कि हमलावर आज एन्क्रिप्टेड डेटा एकत्र कर सकते हैं और भविष्य में क्वांटम कंप्यूटर आने पर उसे डिक्रिप्ट कर सकते हैं।"),
    ("rsa", "RSA और ECC क्लासिकल पब्लिक-की क्रिप्टोग्राफ़ी हैं; भविष्य का शक्तिशाली क्वांटम कंप्यूटर Shor's algorithm की मदद से इन्हें तोड़ सकता है।"),
]

CONCEPT_GLOSS_KN = [
    ("ml-kem", "ML-KEM (NIST FIPS 203) ಎನ್ನುವುದು ನೆಟ್‌ವರ್ಕ್‌ಗಳಲ್ಲಿ ಸುರಕ್ಷಿತವಾಗಿ ಎನ್‌ಕ್ರಿಪ್ಷನ್ ಕೀಗಳನ್ನು ವಿನಿಮಯ ಮಾಡಲು ಬಳಸುವ ಕ್ವಾಂಟಮ್-ಸುರಕ್ಷಿತ ಮಾನದಂಡವಾಗಿದೆ."),
    ("ml-dsa", "ML-DSA (NIST FIPS 204) ಎನ್ನುವುದು ಪ್ರಮಾಣಪತ್ರಗಳು ಮತ್ತು ಪೂರೈಕೆದಾರರ ದೃಢೀಕರಣಗಳನ್ನು ಪರಿಶೀಲಿಸುವ ಪೋಸ್ಟ್-ಕ್ವಾಂಟಮ್ ಡಿಜಿಟಲ್ ಸಹಿ ಮಾನದಂಡವಾಗಿದೆ."),
    ("slh-dsa", "SLH-DSA (NIST FIPS 205) ದೀರ್ಘಕಾಲೀನ ಟ್ರಸ್ಟ್ ಆಧಾರಗಳಿಗಾಗಿ ಬಳಸುವ ಹ್ಯಾಶ್-ಆಧಾರಿತ ಕ್ವಾಂಟಮ್-ಸುರಕ್ಷಿತ ಸಹಿ ಮಾನದಂಡವಾಗಿದೆ."),
    ("hndl", "HNDL (Harvest Now, Decrypt Later) ಎಂದರೆ ದಾಳಿಕೋರರು ಇಂದು ಎನ್‌ಕ್ರಿಪ್ಟ್ ಮಾಡಿದ ಡೇಟಾವನ್ನು ಸಂಗ್ರಹಿಸಿ, ಭವಿಷ್ಯದಲ್ಲಿ ಕ್ವಾಂಟಮ್ ಕಂಪ್ಯೂಟರ್ ಬಂದಾಗ ಅದನ್ನು ಡಿಕ್ರಿಪ್ಟ್ ಮಾಡುವ ಅಪಾಯ."),
    ("rsa", "RSA ಮತ್ತು ECC ಸಾಂಪ್ರದಾಯಿಕ ಪಬ್ಲಿಕ್-ಕೀ ಕ್ರಿಪ್ಟೋಗ್ರಫಿಗಳಾಗಿವೆ; ಭವಿಷ್ಯದ ಶಕ್ತಿಶಾಲಿ ಕ್ವಾಂಟಮ್ ಕಂಪ್ಯೂಟರ್ Shor's algorithm ಬಳಸಿ ಇವುಗಳನ್ನು ಭೇದಿಸಬಹುದು."),
]

NON_EN_HINT_MAP = [
    (r"क्वांटम|तैयारी|ಕ್ವಾಂಟಮ್|ಸಿದ್ಧತೆ", "quantum readiness"),
    (r"सप्लायर|आपूर्तिकर्ता|पार्टनर|ಪೂರೈಕೆದಾರ|ಪಾಲುದಾರ", "suppliers highest risk"),
    (r"जोखिम|रिस्क|ಅಪಾಯ", "risk"),
    (r"सबूत|प्रमाण|कमी|लापता|ಸಾಕ್ಷ್ಯ|ಕೊರತೆ", "missing evidence"),
    (r"माइग्रेशन|अपग्रेड|प्राथमिकता|ಮೈಗ್ರೇಷನ್|ಆದ್ಯತೆ", "migrate first priority"),
    (r"मतलब|क्या है|क्यों|कैसे|समझाएं|ಎಂದರೇನು|ಏನು|ವಿವರಿಸಿ", "what is"),
    (r"रिपोर्ट|सारांश|ವರದಿ|ಸಾರಾಂಶ", "summary"),
]


def detect_language(text: str, preferred: str = "en") -> tuple[str, bool]:
    if re.search(r"[\u0900-\u097F]", text):
        return "hi", True
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "kn", True
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    hi_cues = {"kya", "hai", "kaun", "kholo", "dikhao", "batao", "samjhao", "hamare", "sabse", "suraksha", "kholein"}
    kn_cues = {"yenu", "yaaru", "torsi", "tegeyiri", "namma", "surakshe", "hege", "vivarisi", "yava"}
    if len(tokens & hi_cues) >= 2:
        return "hi", True
    if len(tokens & kn_cues) >= 2:
        return "kn", True
    return (preferred if preferred in SUPPORTED_LANGUAGES else "en"), False


def _augment_query_for_rag(transcript: str) -> str:
    extra: list[str] = []
    for rx, mapped in NON_EN_HINT_MAP:
        if re.search(rx, transcript, re.I):
            extra.append(mapped)
    return f"{transcript} {' '.join(extra)}".strip() if extra else transcript


def _match_route(transcript: str) -> dict[str, Any] | None:
    q = transcript.lower()
    if not NAV_TRIGGERS.search(transcript):
        return None
    best: dict[str, Any] | None = None
    best_len = 0
    for entry in ROUTE_REGISTRY:
        for kw in entry["keywords"]:
            if kw in q and len(kw) > best_len:
                best = entry
                best_len = len(kw)
    return best


def _match_sensitive(transcript: str) -> tuple[str, str] | None:
    for action_type, rx in SENSITIVE_PATTERNS:
        if rx.search(transcript):
            return action_type, sanitize_untrusted_text(transcript, 240)
    return None


def _i18n_phrase(lang: str, key: str, **kw: Any) -> str:
    phrases = {
        "nav_ok": {
            "en": f"Opening {kw.get('label', '')}.",
            "hi": f"{kw.get('label', '')} खोल रहे हैं।",
            "kn": f"{kw.get('label', '')} ತೆರೆಯಲಾಗುತ್ತಿದೆ.",
        },
        "nav_denied": {
            "en": f"Access denied: your current role ({kw.get('role', '')}) is not authorised for {kw.get('label', '')}.",
            "hi": f"अनुमति अस्वीकृत: आपकी भूमिका ({kw.get('role', '')}) को {kw.get('label', '')} खोलने का अधिकार नहीं है।",
            "kn": f"ಅನುಮತಿ ನಿರಾಕರಿಸಲಾಗಿದೆ: ನಿಮ್ಮ ಪಾತ್ರಕ್ಕೆ ({kw.get('role', '')}) {kw.get('label', '')} ತೆರೆಯಲು ಅಧಿಕಾರವಿಲ್ಲ.",
        },
        "confirm_req": {
            "en": f"I understood that you want to perform a sensitive action: '{kw.get('action', '')}'. Please review and confirm explicitly before anything changes.",
            "hi": f"मैं समझ गया कि आप एक संवेदनशील कार्य करना चाहते हैं: '{kw.get('action', '')}'। कृपया पुष्टि करने से पहले इसे स्पष्ट रूप से स्वीकृत करें।",
            "kn": f"ನೀವು ಸೂಕ್ಷ್ಮ ಕ್ರಿಯೆಯನ್ನು ಮಾಡಲು ಬಯಸಿದ್ದೀರಿ ಎಂದು ನಾನು ಅರ್ಥಮಾಡಿಕೊಂಡಿದ್ದೇನೆ: '{kw.get('action', '')}'. ಮುಂದುವರಿಯುವ ಮೊದಲು ದಯವಿಟ್ಟು ಸ್ಪಷ್ಟವಾಗಿ ದೃಢೀಕರಿಸಿ.",
        },
        "nav_unrecognised": {
            "en": "I could not match that navigation command to an authorised Quantum Nexus page. Try saying: 'Open document intelligence' or 'Open network map'.",
            "hi": "यह नेविगेशन कमांड किसी अधिकृत Quantum Nexus पेज से मेल नहीं खाया। उदाहरण के लिए कहें: 'डॉक्यूमेंट इंटेलिजेंस खोलो' या 'नेटवर्क मैप खोलो'।",
            "kn": "ಈ ನ್ಯಾವಿಗೇಷನ್ ಆಜ್ಞೆಯು ಅಧಿಕೃತ Quantum Nexus ಪುಟಕ್ಕೆ ಹೊಂದಿಕೆಯಾಗಲಿಲ್ಲ. ಉದಾಹರಣೆಗೆ: 'ನೆಟ್‌ವರ್ಕ್ ನಕ್ಷೆ ತೆರೆಯಿರಿ' ಅಥವಾ 'ದಾಖಲೆ ಬುದ್ಧಿಮತ್ತೆ ತೆರೆಯಿರಿ' ಎಂದು ಪ್ರಯತ್ನಿಸಿ.",
        },
    }
    return phrases[key].get(lang, phrases[key]["en"])


def _localise_deterministic_reply(
    lang: str,
    mode: str,
    question: str,
    res: dict[str, Any],
) -> tuple[str, str]:
    """Produce deterministic English, Hindi, or Kannada response preserving PQC terms."""
    if lang == "en":
        first_fact = (res["facts"] or [res["answer"]])[0]
        spoken = first_fact if mode == "executive" else " ".join((res["facts"] or [])[:2] + (res["recommendations"] or [])[:1])
        return res["answer"], spoken or res["answer"][:360]

    blob = (question + " " + " ".join(res["facts"])).lower()
    if lang == "hi":
        concepts = [txt for kw, txt in CONCEPT_GLOSS_HI if kw in blob]
        lines = [
            "हिन्दी सारांश (PQC मानक शब्दावली RSA, ECC, ML-KEM, ML-DSA, HNDL, TLS के साथ):" if mode != "executive" else "कार्यकारी सारांश (Executive Summary):",
        ]
        if concepts:
            lines.append("\nमुख्य क्रिप्टोग्राफ़िक जानकारी:\n" + "\n".join(f"- {c}" for c in concepts[:2]))
        if res["facts"]:
            lines.append("\nसत्यापित तथ्य (Verified Facts):\n" + "\n".join(f"- {f}" for f in res["facts"][:4]))
        if res["missing_info"]:
            lines.append("\nअपूर्ण जानकारी (Missing Info):\n" + "\n".join(f"- {m}" for m in res["missing_info"][:3]))
        if res["recommendations"]:
            lines.append("\nअनुशंसित कदम (Recommendations):\n" + "\n".join(f"- {r}" for r in res["recommendations"][:3]))
        if res["assumptions"]:
            lines.append("\nमॉडल मान्यताएं (Assumptions):\n" + "\n".join(f"- {a}" for a in res["assumptions"][:2]))
        answer = "\n".join(lines)
        spoken = (concepts[0] + " ") if concepts else ""
        if res["facts"]:
            spoken += f"सत्यापित जानकारी: {res['facts'][0]}"
        if res["recommendations"]:
            spoken += f" सुझाव: {res['recommendations'][0]}"
        return answer, spoken.strip() or answer[:360]

    # Kannada
    concepts = [txt for kw, txt in CONCEPT_GLOSS_KN if kw in blob]
    lines = [
        "ಕನ್ನಡ ಸಾರಾಂಶ (PQC ತಾಂತ್ರಿಕ ಪದಗಳಾದ RSA, ECC, ML-KEM, ML-DSA, HNDL, TLS ಉಳಿಸಿಕೊಳ್ಳಲಾಗಿದೆ):" if mode != "executive" else "ಕಾರ್ಯನಿರ್ವಾಹಕ ಸಾರಾಂಶ (Executive Summary):",
    ]
    if concepts:
        lines.append("\nಪ್ರಮುಖ ಕ್ರಿಪ್ಟೋಗ್ರಾಫಿಕ್ ಮಾಹಿತಿ:\n" + "\n".join(f"- {c}" for c in concepts[:2]))
    if res["facts"]:
        lines.append("\nದೃಢೀಕೃತ ಸತ್ಯಗಳು (Verified Facts):\n" + "\n".join(f"- {f}" for f in res["facts"][:4]))
    if res["missing_info"]:
        lines.append("\nಲಭ್ಯವಿಲ್ಲದ ಮಾಹಿತಿ (Missing Info):\n" + "\n".join(f"- {m}" for m in res["missing_info"][:3]))
    if res["recommendations"]:
        lines.append("\nಶಿಫಾರಸು ಮಾಡಲಾದ ಕ್ರಮಗಳು (Recommendations):\n" + "\n".join(f"- {r}" for r in res["recommendations"][:3]))
    if res["assumptions"]:
        lines.append("\nಊಹೆಗಳು (Assumptions):\n" + "\n".join(f"- {a}" for a in res["assumptions"][:2]))
    answer = "\n".join(lines)
    spoken = (concepts[0] + " ") if concepts else ""
    if res["facts"]:
        spoken += f"ದೃಢೀಕೃತ ಮಾಹಿತಿ: {res['facts'][0]}"
    if res["recommendations"]:
        spoken += f" ಶಿಫಾರಸು: {res['recommendations'][0]}"
    return answer, spoken.strip() or answer[:360]


def process_voice_command(
    db: Session,
    principal: Principal,
    st,
    transcript: str,
    *,
    selected_language: str = "en",
    auto_detect: bool = True,
    mode: str = "beginner",
    requested_provider: str | None = None,
) -> dict[str, Any]:
    clean_text = sanitize_untrusted_text(transcript.strip(), max_len=1000)
    selected_language = selected_language if selected_language in SUPPORTED_LANGUAGES else "en"
    lang, auto_detected = detect_language(clean_text, selected_language) if auto_detect else (selected_language, False)
    mode = mode if mode in VALID_MODES else "beginner"

    # 1. Sensitive action guard (never execute destructive actions via voice alone)
    sens = _match_sensitive(clean_text)
    if sens:
        action_type, summary = sens
        msg = _i18n_phrase(lang, "confirm_req", action=summary)
        return {
            "command_type": "sensitive_action",
            "transcript": clean_text,
            "language": lang,
            "language_auto_detected": auto_detected,
            "mode": mode,
            "requires_confirmation": True,
            "sensitive_action": {"action_type": action_type, "summary": summary, "executed": False},
            "navigation": None,
            "answer": msg,
            "spoken_text": msg,
            "facts": [f"Recognised sensitive command ({action_type}) requiring explicit human confirmation."],
            "assumptions": [],
            "recommendations": ["Review the intended action and click Confirm only if you deliberately want to proceed."],
            "missing_info": [],
            "citations": [],
            "references": [],
            "proposed_actions": [],
            "provider": "voice-guard",
            "model": "rbac-confirmation-gate",
            "used_fallback": False,
            "fallback_reason": "",
            "notice": "Destructive or sensitive commands are blocked from automatic voice execution until confirmed.",
            "intent": "sensitive_confirmation",
        }

    # 2. Authorised Route Registry navigation
    matched_route = _match_route(clean_text)
    if matched_route:
        allowed = has_permission(principal.role, matched_route["permission"])
        label = matched_route["label"].get(lang, matched_route["label"]["en"])
        if allowed:
            msg = _i18n_phrase(lang, "nav_ok", label=label)
            return {
                "command_type": "navigate",
                "transcript": clean_text,
                "language": lang,
                "language_auto_detected": auto_detected,
                "mode": mode,
                "requires_confirmation": False,
                "navigation": {
                    "authorized": True,
                    "route": matched_route["route"],
                    "route_key": matched_route["key"],
                    "label": label,
                    "permission": matched_route["permission"],
                },
                "answer": msg,
                "spoken_text": msg,
                "facts": [f"Verified permission '{matched_route['permission']}' for role '{principal.role}'. Navigating to {matched_route['route']}."],
                "assumptions": [],
                "recommendations": [],
                "missing_info": [],
                "citations": [],
                "references": [{"type": "page", "id": 0, "label": label, "link": matched_route["route"]}],
                "proposed_actions": [],
                "provider": "voice-router",
                "model": "allowlist-rbac-v1",
                "used_fallback": False,
                "fallback_reason": "",
                "notice": f"Authorised route transition to {matched_route['route']}.",
                "intent": "navigate",
            }
        else:
            msg = _i18n_phrase(lang, "nav_denied", role=principal.role, label=label)
            return {
                "command_type": "navigate",
                "transcript": clean_text,
                "language": lang,
                "language_auto_detected": auto_detected,
                "mode": mode,
                "requires_confirmation": False,
                "navigation": {
                    "authorized": False,
                    "route": None,
                    "route_key": matched_route["key"],
                    "label": label,
                    "permission": matched_route["permission"],
                },
                "answer": msg,
                "spoken_text": msg,
                "facts": [f"Blocked navigation to {matched_route['route']}: missing RBAC permission '{matched_route['permission']}' for role '{principal.role}'."],
                "assumptions": [],
                "recommendations": ["Contact your Organisation Administrator if you need access to this workspace area."],
                "missing_info": [],
                "citations": [],
                "references": [],
                "proposed_actions": [],
                "provider": "voice-router",
                "model": "allowlist-rbac-v1",
                "used_fallback": False,
                "fallback_reason": "",
                "notice": "RBAC enforcement blocked unauthorised voice navigation.",
                "intent": "navigate_denied",
            }

    # Unrecognised explicit nav request (user used "navigate/open/go to" for something unknown)
    if re.search(r"^(navigate|go|open)\s+to\b", clean_text, re.I):
        msg = _i18n_phrase(lang, "nav_unrecognised")
        return {
            "command_type": "unrecognised_navigation",
            "transcript": clean_text,
            "language": lang,
            "language_auto_detected": auto_detected,
            "mode": mode,
            "requires_confirmation": False,
            "navigation": None,
            "answer": msg,
            "spoken_text": msg,
            "facts": ["Recognised navigation phrasing but no authorised Quantum Nexus route matched."],
            "assumptions": [],
            "recommendations": VOICE_SUGGESTIONS.get(lang, VOICE_SUGGESTIONS["en"])[:3],
            "missing_info": [],
            "citations": [],
            "references": [],
            "proposed_actions": [],
            "provider": "voice-router",
            "model": "allowlist-rbac-v1",
            "used_fallback": False,
            "fallback_reason": "",
            "notice": "Unrecognised navigation target; suggested authorised routes.",
            "intent": "navigate_unrecognised",
        }

    # 3. Grounded RAG AI Query (reusing Phase 3 orchestrator)
    rag_query = _augment_query_for_rag(clean_text)
    base_res = answer_question(
        db,
        principal,
        st,
        rag_query,
        mode=mode,
        requested_provider=requested_provider,
        feature="voice_assistant",
    )
    det_answer, det_spoken = _localise_deterministic_reply(lang, mode, clean_text, base_res)

    final_answer = det_answer
    final_provider = base_res["provider"]
    final_model = base_res["model"]
    used_fallback = base_res["used_fallback"]
    fallback_reason = base_res["fallback_reason"]

    # If external LLM is active AND non-English requested, synthesise natural response in target language
    p_info = provider_status()
    if lang != "en" and p_info["external_llm_available"]:
        lang_name = SUPPORTED_LANGUAGES[lang]["label"]
        sys_msg = (
            f"You are Quantum Nexus Voice AI. Translate/synthesise the grounded cybersecurity answer into natural {lang_name} ({SUPPORTED_LANGUAGES[lang]['native_label']}) in {mode} mode.\n"
            f"MANDATORY: Preserve these technical terms untouched in English: {', '.join(PRESERVED_TERMS)}.\n"
            "Do NOT invent numbers, suppliers, or citations outside the provided FACTS/ASSUMPTIONS/RECOMMENDATIONS."
        )
        synth = synthesise_with_fallback(
            db=db,
            org_id=principal.organisation_id,
            user_id=principal.user.id,
            feature=f"voice_{lang}",
            system=sys_msg,
            prompt=json.dumps({
                "question": clean_text,
                "facts": base_res["facts"],
                "assumptions": base_res["assumptions"],
                "recommendations": base_res["recommendations"],
                "missing_info": base_res["missing_info"],
            }),
            deterministic_text=det_answer,
            requested_provider=requested_provider,
        )
        final_answer = synth.text
        final_provider = synth.provider
        final_model = synth.model
        used_fallback = synth.used_fallback
        fallback_reason = synth.fallback_reason or fallback_reason

    spoken_text = det_spoken if (lang == "en" or final_provider == "deterministic") else sanitize_untrusted_text(final_answer, 480)
    return base_res | {
        "command_type": "ai_query",
        "transcript": clean_text,
        "language": lang,
        "language_auto_detected": auto_detected,
        "answer": final_answer,
        "spoken_text": spoken_text,
        "requires_confirmation": False,
        "navigation": None,
        "provider": final_provider,
        "model": final_model,
        "used_fallback": used_fallback,
        "fallback_reason": fallback_reason,
    }


def voice_capabilities(principal: Principal) -> dict[str, Any]:
    p_st = provider_status()
    routes = [
        {
            "key": r["key"],
            "route": r["route"],
            "label": r["label"]["en"],
            "authorized": has_permission(principal.role, r["permission"]),
            "permission": r["permission"],
        }
        for r in ROUTE_REGISTRY
    ]
    return {
        "languages": list(SUPPORTED_LANGUAGES.values()),
        "preferred_language": getattr(principal.user, "preferred_language", "en") or "en",
        "preferred_voice_enabled": getattr(principal.user, "preferred_voice_enabled", True),
        "preferred_ai_mode": getattr(principal.user, "preferred_ai_mode", "beginner") or "beginner",
        "stt_providers": {
            "browser_web_speech": {
                "label": "Browser Web Speech API (SpeechRecognition)",
                "type": "browser_native",
                "note": "Runs in Chromium/Edge/Safari browsers supporting SpeechRecognition; requires microphone permission; no raw audio leaves browser.",
            },
            "openai_whisper": {
                "label": "OpenAI Whisper API",
                "type": "external_api",
                "available": p_st["providers"]["openai"]["available"],
                "note": "Optional backend transcription when an external OpenAI provider key is configured.",
            },
        },
        "tts_providers": {
            "browser_speech_synthesis": {
                "label": "Browser SpeechSynthesis API",
                "type": "browser_native",
                "note": "Uses installed OS/browser voices for English, Hindi (hi-IN), and Kannada (kn-IN) where available.",
            },
            "openai_tts": {
                "label": "External Neural TTS",
                "type": "external_api",
                "available": p_st["providers"]["openai"]["available"],
                "note": "Optional cloud neural voice when an external OpenAI provider key is configured.",
            },
        },
        "privacy": {
            "raw_audio_stored": False,
            "statement": "Raw microphone audio is never recorded or stored on Quantum Nexus servers; only text transcriptions and AI replies are persisted in workspace conversation history.",
        },
        "authorised_routes": routes,
        "suggestions": VOICE_SUGGESTIONS,
        "ai_provider_status": p_st,
    }
