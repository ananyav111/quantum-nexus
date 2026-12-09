"""Static reference data for the synthetic demonstration ecosystem.

ALL organisations, suppliers, people, assets and results below are FICTIONAL demonstration data.
Any resemblance to real companies' names is coincidental; nothing here represents a real security
assessment of any real organisation.
"""

DEMO_PASSWORD = "QuantumNexus#2026"

BUSINESS_SERVICES = [
    ("Retail Online Banking", 5),
    ("Mobile Banking", 5),
    ("Card Payments", 5),
    ("Interbank Settlement", 5),
    ("Corporate Treasury", 4),
    ("Customer Identity & Onboarding", 5),
    ("Loan Origination", 4),
    ("Wealth Management", 4),
    ("ATM Network", 4),
    ("Fraud Detection", 4),
    ("Regulatory Reporting", 4),
    ("Data & Analytics", 3),
    ("Workforce Access", 4),
    ("Contact Centre", 3),
    ("Open Banking APIs", 5),
    ("Records & Document Archive", 4),
    ("Employee Benefits Administration", 3),
]

# application name, criticality, [business services it supports]
APPLICATIONS = [
    ("Online Banking Web App", 5, ["Retail Online Banking"]),
    ("Mobile Banking Backend", 5, ["Mobile Banking"]),
    ("Core Banking Platform", 5, ["Retail Online Banking", "Mobile Banking", "Interbank Settlement", "Corporate Treasury", "Loan Origination"]),
    ("Payment Switch", 5, ["Card Payments", "Interbank Settlement"]),
    ("Card Management System", 4, ["Card Payments", "ATM Network"]),
    ("API Gateway", 5, ["Open Banking APIs", "Mobile Banking", "Retail Online Banking"]),
    ("Customer IAM Platform", 5, ["Customer Identity & Onboarding", "Retail Online Banking", "Mobile Banking", "Open Banking APIs", "Wealth Management"]),
    ("Workforce SSO", 4, ["Workforce Access", "Contact Centre", "Regulatory Reporting"]),
    ("Loan Origination System", 4, ["Loan Origination"]),
    ("Wealth Portal", 4, ["Wealth Management"]),
    ("ATM Controller", 4, ["ATM Network"]),
    ("Fraud Analytics Engine", 4, ["Fraud Detection", "Card Payments"]),
    ("Regulatory Reporting Platform", 4, ["Regulatory Reporting"]),
    ("Enterprise Data Lake", 3, ["Data & Analytics", "Fraud Detection", "Regulatory Reporting"]),
    ("Contact Centre Platform", 3, ["Contact Centre"]),
    ("Document Management System", 4, ["Records & Document Archive", "Loan Origination"]),
    ("HR & Benefits Portal", 3, ["Employee Benefits Administration"]),
]

INFRASTRUCTURE = [
    ("HSM Cluster", 5, ["Payment Switch", "Core Banking Platform", "Card Management System"]),
    ("Kubernetes Platform", 4, ["Online Banking Web App", "Mobile Banking Backend", "API Gateway", "Fraud Analytics Engine"]),
    ("Corporate VPN & Network Edge", 4, ["Workforce SSO", "Contact Centre Platform"]),
    ("Primary Data Centre", 5, ["Core Banking Platform", "Payment Switch", "ATM Controller"]),
]

# Named suppliers. profile drives assets/evidence generation.
NAMED_SUPPLIERS = [
    {
        "name": "CloudSphere Technologies", "category": "cloud_provider", "industry": "Cloud Infrastructure", "tier": 1, "criticality": 5,
        "profile": "in_progress", "internet_exposed": True, "data_sensitivity": "restricted", "data_lifetime_years": 10, "migration_years_estimate": 2.5,
        "target": "2027-12-31", "assets": 62, "country": "Ireland",
        "description": "Public cloud hosting for digital channels, container platform and analytics workloads.",
        "edges": [("hosts", "Kubernetes Platform", 0.9, False), ("hosts", "Online Banking Web App", 0.85, False), ("hosts", "Mobile Banking Backend", 0.85, False),
                  ("hosts", "Enterprise Data Lake", 0.8, False), ("hosts", "Wealth Portal", 0.7, True)],
    },
    {
        "name": "SecureID Systems", "category": "identity_provider", "industry": "Identity & Access Management", "tier": 1, "criticality": 5,
        "profile": "secureid", "internet_exposed": True, "data_sensitivity": "restricted", "data_lifetime_years": 10, "migration_years_estimate": 3,
        "target": "2026-09-30", "assets": 48, "country": "United States",
        "description": "Customer and workforce identity provider: SAML/OIDC federation, MFA and token services.",
        "edges": [("authenticates_through", "Customer IAM Platform", 0.95, False), ("authenticates_through", "Workforce SSO", 0.9, False),
                  ("authenticates_through", "Online Banking Web App", 0.85, False), ("authenticates_through", "Mobile Banking Backend", 0.85, False),
                  ("authenticates_through", "API Gateway", 0.8, False), ("authenticates_through", "Wealth Portal", 0.75, False)],
    },
    {
        "name": "NetTrust Certificate Services", "category": "certificate_authority", "industry": "Public Key Infrastructure", "tier": 1, "criticality": 5,
        "profile": "nettrust", "internet_exposed": True, "data_sensitivity": "confidential", "data_lifetime_years": 20, "migration_years_estimate": 3,
        "target": "2028-06-30", "assets": 34, "country": "Netherlands",
        "description": "Public and private certificate authority issuing TLS, code-signing and device certificates.",
        "edges": [("issues_certificates_for", "Online Banking Web App", 0.7, False), ("issues_certificates_for", "API Gateway", 0.7, False),
                  ("issues_certificates_for", "Mobile Banking Backend", 0.65, False), ("issues_certificates_for", "Payment Switch", 0.6, False),
                  ("issues_certificates_for", "Customer IAM Platform", 0.6, False), ("issues_certificates_for", "Workforce SSO", 0.6, True)],
    },
    {
        "name": "PaymentCore Services", "category": "payment_gateway", "industry": "Payments Processing", "tier": 1, "criticality": 5,
        "profile": "classical_low", "internet_exposed": True, "data_sensitivity": "restricted", "data_lifetime_years": 7, "migration_years_estimate": 2.5,
        "target": "2027-06-30", "assets": 40, "country": "United Kingdom",
        "description": "Card acquiring, tokenisation and scheme connectivity for card and real-time payments.",
        "edges": [("integrates_with", "Payment Switch", 0.9, False), ("integrates_with", "Card Management System", 0.8, False),
                  ("integrates_with", "Fraud Analytics Engine", 0.5, True)],
    },
    {
        "name": "DataBridge Infrastructure", "category": "data_centre", "industry": "Data Centre & Colocation", "tier": 1, "criticality": 5,
        "profile": "classical_med", "internet_exposed": False, "data_sensitivity": "restricted", "data_lifetime_years": 15, "migration_years_estimate": 3,
        "target": "2028-12-31", "assets": 38, "country": "Singapore",
        "description": "Colocation, replication links and managed key storage for core banking systems.",
        "edges": [("provides_infrastructure_to", "Primary Data Centre", 0.95, False), ("provides_infrastructure_to", "HSM Cluster", 0.8, False),
                  ("provides_infrastructure_to", "Core Banking Platform", 0.85, False), ("provides_infrastructure_to", "ATM Controller", 0.6, True)],
    },
    {
        "name": "HealthVault Systems", "category": "software_vendor", "industry": "Health Benefits Data Processing", "tier": 1, "criticality": 3,
        "profile": "incomplete", "internet_exposed": True, "data_sensitivity": "restricted", "data_lifetime_years": 30, "migration_years_estimate": 2,
        "target": None, "assets": 22, "country": "Canada",
        "description": "Processes employee health-benefit records with long statutory retention requirements.",
        "edges": [("integrates_with", "HR & Benefits Portal", 0.9, False), ("integrates_with", "Document Management System", 0.4, True)],
    },
    {
        "name": "CryptoLib Solutions", "category": "software_vendor", "industry": "Cryptographic Software", "tier": 2, "criticality": 4,
        "profile": "cryptolib", "internet_exposed": False, "data_sensitivity": "internal", "data_lifetime_years": 5, "migration_years_estimate": 1.5,
        "target": "2027-03-31", "assets": 30, "country": "Germany",
        "description": "Embedded cryptographic library used by several Tier 1 suppliers (TLS, signing, key wrapping).",
        "supplier_edges": [("supplies", "SecureID Systems", 0.8), ("supplies", "PaymentCore Services", 0.8), ("supplies", "CloudSphere Technologies", 0.5),
                           ("supplies", "HealthVault Systems", 0.7)],
    },
    {
        "name": "IdentityFlow Technologies", "category": "software_vendor", "industry": "Identity SDKs", "tier": 2, "criticality": 4,
        "profile": "classical_med", "internet_exposed": False, "data_sensitivity": "confidential", "data_lifetime_years": 8, "migration_years_estimate": 2,
        "target": "2027-09-30", "assets": 26, "country": "Israel",
        "description": "Authentication SDKs and 3-D Secure components embedded in identity and payment platforms.",
        "supplier_edges": [("supplies", "SecureID Systems", 0.75), ("supplies", "PaymentCore Services", 0.6)],
    },
    {
        "name": "SecureCompute Services", "category": "infrastructure", "industry": "Hardware Security Modules", "tier": 2, "criticality": 5,
        "profile": "verified", "internet_exposed": False, "data_sensitivity": "restricted", "data_lifetime_years": 15, "migration_years_estimate": 1,
        "target": "2026-06-30", "assets": 28, "country": "Switzerland",
        "description": "HSM appliances and firmware used for key custody by the data-centre and payment providers.",
        "supplier_edges": [("supplies", "DataBridge Infrastructure", 0.85), ("supplies", "PaymentCore Services", 0.8)],
    },
    {
        "name": "InfraGrid Networks", "category": "infrastructure", "industry": "Network Transit & DNS", "tier": 3, "criticality": 4,
        "profile": "stale", "internet_exposed": True, "data_sensitivity": "internal", "data_lifetime_years": 5, "migration_years_estimate": 2,
        "target": None, "assets": 24, "country": "United States",
        "description": "Network transit, managed DNS and DDoS scrubbing for upstream infrastructure suppliers.",
        "supplier_edges": [("provides_infrastructure_to", "SecureCompute Services", 0.5), ("provides_infrastructure_to", "IdentityFlow Technologies", 0.6)],
    },
]

PREFIXES = [
    "Altavia", "Brightwell", "Corvane", "Deltaro", "Everline", "Fenmore", "Granitepeak", "Halcyra", "Ironleaf", "Juniperidge",
    "Kestrova", "Lumora", "Marrowind", "Northvale", "Orbisca", "Pinecrest", "Quillon", "Riverstone", "Sablewood", "Tidewell",
    "Umbrion", "Vantora", "Westerly", "Xylent", "Yarrowby", "Zenlight", "Ashgrove", "Bluecairn", "Cobaltine", "Driftmoor",
    "Emberlane", "Foxhollow", "Glimmerton", "Hollowmere", "Islecrest", "Jadewick", "Kindlewood", "Larkspire", "Mosswater", "Nimbusk",
]

CATEGORY_SUFFIX = {
    "software_vendor": ["Software", "Systems", "Labs"],
    "cloud_provider": ["Cloud", "Hosting"],
    "managed_service": ["Managed Services", "Operations"],
    "infrastructure": ["Networks", "Infrastructure"],
    "payment_gateway": ["Payments"],
    "data_centre": ["Data Centres"],
    "telecom": ["Telecom"],
    "analytics": ["Analytics"],
    "messaging": ["Messaging"],
    "consulting": ["Consulting"],
}

CATEGORY_INDUSTRY = {
    "software_vendor": "Enterprise Software",
    "cloud_provider": "Cloud Services",
    "managed_service": "Managed IT Services",
    "infrastructure": "Infrastructure",
    "payment_gateway": "Payments",
    "data_centre": "Data Centres",
    "telecom": "Telecommunications",
    "analytics": "Data & Analytics",
    "messaging": "Customer Communications",
    "consulting": "Professional Services",
}

# asset templates: (asset_type, algorithm, key_size, usage)
ASSET_TEMPLATES = {
    "default": [
        ("tls_endpoint", "ECDHE", 256, "key_exchange"), ("tls_endpoint", "RSA", 2048, "key_exchange"), ("certificate", "RSA", 2048, "authentication"),
        ("certificate", "ECDSA", 256, "authentication"), ("api_gateway", "ECDHE", 256, "key_exchange"), ("library", "RSA", 3072, "encryption"),
        ("code_signing", "RSA", 3072, "signature"), ("ssh_key", "ECDSA", 256, "authentication"), ("database_encryption", "AES-256-GCM", 256, "encryption"),
        ("vpn", "DH", 2048, "key_exchange"), ("token_signing", "ECDSA", 256, "signature"), ("backup_encryption", "RSA", 2048, "encryption"),
    ],
    "identity_provider": [
        ("saml_signing", "RSA", 2048, "signature"), ("token_signing", "ECDSA", 256, "signature"), ("tls_endpoint", "ECDHE", 256, "key_exchange"),
        ("mfa_channel", "ECDH", 256, "key_exchange"), ("key_wrapping", "RSA", 2048, "encryption"), ("certificate", "RSA", 2048, "authentication"),
    ],
    "certificate_authority": [
        ("root_ca", "RSA", 4096, "signature"), ("issuing_ca", "ECDSA", 384, "signature"), ("ocsp_signing", "RSA", 2048, "signature"),
        ("tls_endpoint", "ECDHE", 256, "key_exchange"), ("timestamping", "RSA", 3072, "signature"),
    ],
    "payment_gateway": [
        ("tls_endpoint", "ECDHE", 256, "key_exchange"), ("key_wrapping", "RSA", 2048, "encryption"), ("tokenisation", "AES-256-GCM", 256, "encryption"),
        ("certificate", "RSA", 2048, "authentication"), ("message_signing", "ECDSA", 256, "signature"), ("hsm_key", "RSA", 2048, "encryption"),
    ],
    "data_centre": [
        ("replication_link", "DH", 2048, "key_exchange"), ("vpn", "ECDH", 384, "key_exchange"), ("storage_encryption", "AES-256-XTS", 256, "encryption"),
        ("management_plane", "RSA", 2048, "authentication"), ("certificate", "RSA", 2048, "authentication"), ("key_wrapping", "RSA", 3072, "encryption"),
    ],
}

COMPLIANCE_NOTE = (
    "Demonstration data. Fictional organisations and suppliers. Simulated discovery, scan and test results are labelled as such and "
    "do not represent assessments of any real company."
)

MARKET_ENTRIES = [
    {
        "solution_category": "Third-party risk management (TPRM) platforms",
        "examples": "OneTrust Third-Party Risk Management; ServiceNow Third-party Risk Management",
        "description": "Vendor inventory, intake, questionnaire-based assessments, risk scoring and remediation workflows across many risk domains.",
        "capabilities": {
            "supplier_inventory": "documented", "questionnaires": "documented", "evidence_collection": "documented",
            "quantum_specific_readiness": "not_evaluated", "evidence_confidence_scoring": "not_evaluated", "multi_tier_mapping": "varies",
            "blast_radius": "not_evaluated", "record_lifetime_urgency": "not_evaluated", "financial_exposure": "varies", "dependency_aware_migration": "not_evaluated",
        },
        "sources": [
            {"label": "OneTrust — Third-Party Risk Management (vendor site)", "url": "https://www.onetrust.com/"},
            {"label": "ServiceNow — Third-party Risk Management (vendor site)", "url": "https://www.servicenow.com/"},
        ],
        "notes": "General TPRM capabilities are well documented by these vendors. PQC-specific features were NOT evaluated here; vendors may offer or add them. Verify against current vendor documentation before presenting.",
    },
    {
        "solution_category": "Cyber-risk ratings & intelligence",
        "examples": "Bitsight",
        "description": "Outside-in security ratings and third-party/ecosystem risk monitoring based on externally observable data.",
        "capabilities": {
            "supplier_inventory": "documented", "questionnaires": "varies", "evidence_collection": "varies",
            "quantum_specific_readiness": "not_evaluated", "evidence_confidence_scoring": "not_evaluated", "multi_tier_mapping": "varies",
            "blast_radius": "not_evaluated", "record_lifetime_urgency": "not_evaluated", "financial_exposure": "varies", "dependency_aware_migration": "not_evaluated",
        },
        "sources": [{"label": "Bitsight (vendor site)", "url": "https://www.bitsight.com/"}],
        "notes": "Strong continuous external monitoring. Coverage of supplier PQC posture was not evaluated here. Verify before presenting.",
    },
    {
        "solution_category": "Cryptographic discovery & CBOM tools",
        "examples": "Commercial and open-source crypto inventory scanners (category)",
        "description": "Discover cryptographic usage in code, binaries, certificates and network traffic; produce cryptographic bills of materials.",
        "capabilities": {
            "supplier_inventory": "not_evaluated", "questionnaires": "not_evaluated", "evidence_collection": "varies",
            "quantum_specific_readiness": "documented", "evidence_confidence_scoring": "not_evaluated", "multi_tier_mapping": "not_evaluated",
            "blast_radius": "not_evaluated", "record_lifetime_urgency": "varies", "financial_exposure": "not_evaluated", "dependency_aware_migration": "varies",
        },
        "sources": [{"label": "CycloneDX CBOM specification", "url": "https://cyclonedx.org/capabilities/cbom/"}],
        "notes": "Typically focused on an organisation's own estate. Quantum Nexus ingests CBOMs rather than replacing these tools.",
    },
    {
        "solution_category": "Governance, risk & compliance (GRC) platforms",
        "examples": "Integrated risk management suites (category)",
        "description": "Policies, controls, risk registers, audits and reporting.",
        "capabilities": {
            "supplier_inventory": "documented", "questionnaires": "documented", "evidence_collection": "documented",
            "quantum_specific_readiness": "not_evaluated", "evidence_confidence_scoring": "not_evaluated", "multi_tier_mapping": "varies",
            "blast_radius": "not_evaluated", "record_lifetime_urgency": "not_evaluated", "financial_exposure": "varies", "dependency_aware_migration": "not_evaluated",
        },
        "sources": [],
        "notes": "Category-level entry. Quantum Nexus is intended to complement a GRC system of record via export/API.",
    },
    {
        "solution_category": "Manual questionnaires & spreadsheets",
        "examples": "Email + spreadsheet trackers",
        "description": "Common baseline: ad-hoc supplier questionnaires and manual tracking.",
        "capabilities": {
            "supplier_inventory": "varies", "questionnaires": "varies", "evidence_collection": "varies",
            "quantum_specific_readiness": "varies", "evidence_confidence_scoring": "varies", "multi_tier_mapping": "varies",
            "blast_radius": "varies", "record_lifetime_urgency": "varies", "financial_exposure": "varies", "dependency_aware_migration": "varies",
        },
        "sources": [],
        "notes": "Flexible but fragmented, hard to keep current and difficult to audit.",
    },
    {
        "solution_category": "PQC migration guidance",
        "examples": "NIST NCCoE SP 1800-38 (Migration to PQC); NIST FIPS 203/204/205; NIST IR 8547 (draft transition guidance)",
        "description": "Authoritative guidance and standards for discovery, prioritisation and algorithm selection. Guidance, not software.",
        "capabilities": {
            "supplier_inventory": "not_applicable", "questionnaires": "not_applicable", "evidence_collection": "not_applicable",
            "quantum_specific_readiness": "documented", "evidence_confidence_scoring": "not_applicable", "multi_tier_mapping": "not_applicable",
            "blast_radius": "not_applicable", "record_lifetime_urgency": "documented", "financial_exposure": "not_applicable", "dependency_aware_migration": "documented",
        },
        "sources": [
            {"label": "NIST — Post-Quantum Cryptography project", "url": "https://csrc.nist.gov/projects/post-quantum-cryptography"},
            {"label": "NIST NCCoE — Migration to Post-Quantum Cryptography", "url": "https://www.nccoe.nist.gov/crypto-agility-considerations-migrating-post-quantum-cryptographic-algorithms"},
        ],
        "notes": "Quantum Nexus aligns its algorithm guidance with FIPS 203/204/205. Its risk weights are its own and are not NIST formulas.",
    },
    {
        "solution_category": "Quantum Nexus (proposed)",
        "examples": "This platform",
        "description": "Integrates quantum-specific supplier readiness, evidence confidence, multi-tier dependency mapping, blast radius, record-lifetime urgency, financial exposure and dependency-aware migration planning.",
        "capabilities": {
            "supplier_inventory": "documented", "questionnaires": "documented", "evidence_collection": "documented",
            "quantum_specific_readiness": "documented", "evidence_confidence_scoring": "documented", "multi_tier_mapping": "documented",
            "blast_radius": "documented", "record_lifetime_urgency": "documented", "financial_exposure": "documented", "dependency_aware_migration": "documented",
        },
        "sources": [],
        "notes": "Prototype. Differentiation is in the integration of these capabilities, not a claim that others lack any single one.",
    },
]

QUESTIONNAIRE = [
    {"key": "has_crypto_inventory", "label": "Do you maintain a cryptographic inventory (CBOM) for services provided to us?", "type": "choice", "options": ["yes_complete", "yes_partial", "no"]},
    {"key": "kex_algorithms", "label": "Which key-establishment algorithms protect our data in transit?", "type": "multi", "options": ["RSA", "ECDHE", "DH", "X25519MLKEM768 (hybrid)", "ML-KEM-768", "Unknown"]},
    {"key": "signature_algorithms", "label": "Which signature algorithms do you use for certificates/tokens?", "type": "multi", "options": ["RSA", "ECDSA", "EdDSA", "ML-DSA", "SLH-DSA", "Unknown"]},
    {"key": "hybrid_tls_supported", "label": "Do your externally facing endpoints support hybrid ML-KEM TLS key exchange?", "type": "choice", "options": ["yes_all", "yes_some", "planned", "no"]},
    {"key": "pqc_roadmap", "label": "Do you have a documented PQC migration roadmap?", "type": "choice", "options": ["yes_approved", "draft", "no"]},
    {"key": "target_date", "label": "Committed date for completing PQC migration of services provided to us", "type": "date"},
    {"key": "data_retention_years", "label": "How many years must our data held by you remain confidential?", "type": "number"},
    {"key": "sub_suppliers", "label": "List sub-suppliers involved in delivering the service (comma separated)", "type": "text"},
    {"key": "crypto_agility", "label": "Can algorithms be changed via configuration without code changes?", "type": "choice", "options": ["yes", "partially", "no"]},
    {"key": "pqc_ready_claim", "label": "Do you declare the services provided to us as PQC-ready today?", "type": "choice", "options": ["yes", "no"]},
]
