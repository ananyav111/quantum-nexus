"""Multi-industry configuration registry & assessment templates.

Industry profiles adapt supplier categories, criticality explanations, HNDL retention guidance,
supplementary assessment questions, and business-impact explanations. They NEVER alter or
distort the underlying cryptographic risk, confidence, or Mosca mathematical formulas.
"""
from __future__ import annotations

import copy
import re
from typing import Any

LEGACY_CATEGORIES = [
    "cloud_provider",
    "identity_provider",
    "certificate_authority",
    "payment_gateway",
    "data_centre",
    "software_vendor",
    "infrastructure",
    "managed_service",
    "telecom",
    "analytics",
    "messaging",
    "consulting",
]

DEFAULT_CRITICALITY_SCALE = {
    "1": "Low — non-critical back-office tooling with negligible service impact",
    "2": "Moderate — supporting tool; brief outage causes minor inconvenience",
    "3": "Elevated — operational dependency for internal teams or regional workflows",
    "4": "High — core business workflow or sensitive data processor",
    "5": "Mission-critical — foundational infrastructure, customer-facing service, or high-sensitivity records",
}


def _cat(key: str, label: str, crit: int, life: float, note: str) -> dict[str, Any]:
    return {"key": key, "label": label, "default_criticality": crit, "typical_lifetime_years": life, "impact_note": note}


INDUSTRIES: dict[str, dict[str, Any]] = {
    "banking_finance": {
        "key": "banking_finance",
        "label": "Banking & Financial Services",
        "summary": "Payment rails, identity providers, certificate authorities, core banking clouds, and financial clearing partners.",
        "impact_explanation": "Payment settlement, authentication tokens, and long-retention financial ledgers rely heavily on RSA/ECC. Compromise risks fraudulent settlement, forged identity assertions, and Harvest-Now-Decrypt-Later exposure on regulated customer records.",
        "hndl_focus": "Customer financial records, KYC/AML archives, audit ledgers, and root CA lifetimes (typically 7–20 years).",
        "criticality_scale": {
            "1": "Low — internal office utilities with no customer or payment data",
            "2": "Moderate — reporting or analytics support with non-sensitive data",
            "3": "Elevated — internal banking operations or regional partner gateway",
            "4": "High — mobile/web banking channels, fraud detection, or treasury apps",
            "5": "Mission-critical — payment settlement, core identity/SSO, HSMs, or root PKI",
        },
        "evidence_priorities": [
            "Independent PQC readiness audit or verified CBOM for payment & identity endpoints",
            "Certificate chain & root CA validity check (ML-DSA / SLH-DSA migration milestones)",
            "Hybrid TLS (X25519MLKEM768) compatibility testing on customer-facing APIs",
        ],
        "supplier_categories": [
            _cat("payment_gateway", "Payment Gateway & Clearing", 5, 10, "Handles payment authorisation and card/wire settlement traffic."),
            _cat("identity_provider", "Identity & SSO Provider", 5, 10, "Issues authentication tokens and SAML/OIDC assertions across banking apps."),
            _cat("certificate_authority", "Certificate Authority & PKI", 5, 20, "Signs certificates whose trust anchors often span 10–25 years."),
            _cat("cloud_provider", "Cloud Infrastructure", 5, 10, "Hosts core banking workloads and key-management planes."),
            _cat("data_centre", "Colocation & HSM Hosting", 4, 12, "Provides physical network and hardware security module infrastructure."),
            _cat("software_vendor", "Banking Software Vendor", 4, 10, "Supplies core ledger, treasury, or cryptographic SDKs."),
            _cat("analytics", "Risk & Fraud Analytics", 3, 7, "Processes customer transaction patterns and behavioural telemetry."),
            _cat("managed_service", "Managed Security / IT", 3, 5, "Operates monitoring, SIEM, or managed endpoints."),
        ],
        "assessment_questions": [
            {"key": "ind_payment_rails", "label": "Do your services process payment clearing, cardholder data, or interbank settlement traffic?", "type": "choice", "options": ["yes_critical", "yes_indirect", "no"]},
            {"key": "ind_hsm_roadmap", "label": "Do your HSMs / KMS support ML-KEM or ML-DSA firmware upgrades?", "type": "choice", "options": ["yes_verified", "vendor_roadmap", "unknown", "no"]},
        ],
    },
    "healthcare": {
        "key": "healthcare",
        "label": "Healthcare",
        "summary": "Electronic Patient Records (EPR), diagnostic labs, medical device vendors, telehealth clouds, and health-identity platforms.",
        "impact_explanation": "Patient medical records and genetic/diagnostic histories cannot be rotated like passwords and often require 25–50+ years of confidentiality, making healthcare acutely exposed to Harvest-Now-Decrypt-Later attacks as well as clinical availability risks.",
        "hndl_focus": "Electronic Patient Records, diagnostic imaging, genomic/lab data, and clinical audit trails (typically 20–50 years).",
        "criticality_scale": {
            "1": "Low — administrative scheduling or non-clinical facility tools",
            "2": "Moderate — back-office billing or non-urgent analytics",
            "3": "Elevated — outpatient portals, pharmacy messaging, or lab reporting",
            "4": "High — diagnostic imaging archives, telehealth, or health data exchange",
            "5": "Mission-critical — Electronic Patient Records (EPR), ICU/life-safety devices, clinical identity",
        },
        "evidence_priorities": [
            "Cryptographic inventory (CBOM) for EPR storage, HL7/FHIR APIs, and medical device telemetry",
            "Data-retention alignment check under Mosca X+Y>Z for 25+ year clinical records",
            "Certificate & firmware-signing readiness for connected clinical equipment",
        ],
        "supplier_categories": [
            _cat("ehr_platform", "EHR / EPR Platform", 5, 30, "Stores and exchanges longitudinal patient health records."),
            _cat("medical_equipment", "Medical Equipment & IoMT", 5, 20, "Connected clinical devices with long firmware and certificate lifecycles."),
            _cat("clinical_lab", "Diagnostic & Lab Partner", 4, 25, "Transfers pathology, imaging, and genomic test records."),
            _cat("identity_provider", "Clinical Identity & Access", 5, 15, "Controls clinician and patient portal authentication."),
            _cat("cloud_provider", "Healthcare Cloud Hosting", 4, 25, "Hosts encrypted health records and backup vaults."),
            _cat("software_vendor", "Clinical Software Vendor", 4, 15, "Provides pharmacy, triage, or imaging software."),
            _cat("messaging", "Patient Messaging & Telehealth", 3, 10, "Handles encrypted clinical consultations and notifications."),
        ],
        "assessment_questions": [
            {"key": "ind_phi_retention", "label": "What is the maximum statutory retention period (years) for clinical/patient records you handle?", "type": "number"},
            {"key": "ind_device_firmware", "label": "Are connected clinical devices or medical software signed with upgradeable PQC-ready mechanisms?", "type": "choice", "options": ["yes_supported", "planned", "legacy_locked", "not_applicable"]},
        ],
    },
    "pharmaceuticals": {
        "key": "pharmaceuticals",
        "label": "Pharmaceuticals",
        "summary": "Clinical trial CROs, drug formulation R&D labs, GMP contract manufacturers, cold-chain telemetry, and regulatory submission portals.",
        "impact_explanation": "Drug discovery IP, clinical trial datasets, and manufacturing batch integrity carry multi-decade commercial and patient-safety sensitivity. Harvested R&D traffic or compromised batch-signing keys threaten both IP and supply-chain safety.",
        "hndl_focus": "Clinical trial records, patent/formulation IP, and GMP compliance archives (typically 15–30 years).",
        "criticality_scale": {
            "1": "Low — general corporate or facility support vendors",
            "2": "Moderate — non-GxP office analytics or travel/procurement tools",
            "3": "Elevated — packaging, labelling, or regional distribution tracking",
            "4": "High — clinical trial data management (EDC) or cold-chain telemetry",
            "5": "Mission-critical — R&D IP vaults, GMP manufacturing execution, regulatory submission PKI",
        },
        "evidence_priorities": [
            "Encrypted data-in-transit inventory across CROs and R&D collaboration portals",
            "Digital signature readiness for GxP / FDA 21 CFR Part 11 electronic records",
            "Cold-chain IoT and serialization certificate lifecycle inspection",
        ],
        "supplier_categories": [
            _cat("clinical_cro", "Clinical Research Org (CRO)", 5, 25, "Collects and transfers sensitive Phase I–III trial datasets."),
            _cat("pharma_manufacturing", "GMP Contract Manufacturer", 5, 20, "Relies on signed batch records and validated OT systems."),
            _cat("cold_chain_logistics", "Cold-Chain Logistics & IoT", 4, 10, "Monitors biologics temperature telemetry and chain-of-custody."),
            _cat("research_lab", "External R&D Laboratory", 5, 25, "Exchanges proprietary molecular and assay intellectual property."),
            _cat("certificate_authority", "GxP Signing & PKI", 5, 15, "Signs validated electronic batch and regulatory submissions."),
            _cat("cloud_provider", "Validated Life-Sciences Cloud", 4, 20, "Hosts GxP and trial repositories."),
        ],
        "assessment_questions": [
            {"key": "ind_gxp_signatures", "label": "Are GxP / regulatory electronic signatures covered by your cryptographic migration roadmap?", "type": "choice", "options": ["yes_scheduled", "in_review", "no", "not_applicable"]},
            {"key": "ind_trial_ip", "label": "Do you store or transmit pre-patent R&D or clinical trial data?", "type": "choice", "options": ["yes_high_sensitivity", "yes_limited", "no"]},
        ],
    },
    "aerospace": {
        "key": "aerospace",
        "label": "Aerospace",
        "summary": "Avionics software vendors, airframe component suppliers, flight-telemetry providers, MRO partners, and engineering CAD clouds.",
        "impact_explanation": "Aircraft platforms operate for 25–40 years; firmware-signing keys, maintenance logs, and engineering IP must remain trustworthy and confidential across decades. Weak upstream cryptographic libraries create systemic fleet-wide risk.",
        "hndl_focus": "Airframe CAD/IP, avionics firmware signing anchors, and airworthiness records (typically 20–40 years).",
        "criticality_scale": {
            "1": "Low — non-engineering administrative vendors",
            "2": "Moderate — ground-support scheduling or facility logistics",
            "3": "Elevated — MRO tracking or general component suppliers",
            "4": "High — flight-operations data links, CAD/PLM engineering clouds",
            "5": "Mission-critical — avionics firmware signing, flight-control software, root PKI",
        },
        "evidence_priorities": [
            "Long-lived firmware & software-update signature verification (ML-DSA / SLH-DSA readiness)",
            "PLM/CAD supply-chain file-transfer encryption CBOM",
            "Shared cryptographic library dependency mapping across Tier 1–3 avionics vendors",
        ],
        "supplier_categories": [
            _cat("avionics_vendor", "Avionics & Flight Systems", 5, 35, "Delivers embedded software and signed firmware updates with multi-decade lifespans."),
            _cat("component_supplier", "Tier-1/2 Airframe Supplier", 4, 25, "Exchanges controlled engineering specifications and quality certificates."),
            _cat("mro_provider", "MRO & Maintenance Partner", 4, 20, "Maintains signed airworthiness and telemetry records."),
            _cat("certificate_authority", "Aerospace Root PKI", 5, 30, "Anchors aircraft part and software authenticity."),
            _cat("cloud_provider", "Engineering PLM / Cloud", 4, 25, "Stores proprietary propulsion and airframe designs."),
            _cat("software_vendor", "Embedded / Simulation Software", 4, 20, "Provides cryptographic libraries or flight simulation stacks."),
        ],
        "assessment_questions": [
            {"key": "ind_firmware_lifespan", "label": "What is the expected field service lifetime (years) of firmware or signed hardware you supply?", "type": "number"},
            {"key": "ind_hash_sig", "label": "Have you evaluated stateful/stateless hash-based signatures (LMS/XMSS or FIPS 205 SLH-DSA) for long-lived code signing?", "type": "choice", "options": ["adopted", "evaluating", "planned", "no"]},
        ],
    },
    "defence": {
        "key": "defence",
        "label": "Defence",
        "summary": "Prime contractors, tactical communications, secure hardware/HSM suppliers, intelligence systems, and sub-tier component manufacturers.",
        "impact_explanation": "Defence systems face immediate nation-state HNDL collection threats and strict CNSA 2.0 transition timelines. Compromised sub-tier contractors or classical VPN/key-exchange links expose multi-decade strategic data.",
        "hndl_focus": "Classified/controlled technical data (CUI), tactical comms, and mission-system trust anchors (typically 25–50 years).",
        "criticality_scale": {
            "1": "Low — commercial off-the-shelf non-operational suppliers",
            "2": "Moderate — unclassified facility or logistics support",
            "3": "Elevated — sub-tier component suppliers handling controlled specs",
            "4": "High — CUI-handling engineering, secure cloud, or identity systems",
            "5": "Mission-critical — tactical comms, weapons/mission software signing, NSA CNSA 2.0 scope",
        },
        "evidence_priorities": [
            "CNSA 2.0 alignment assessment (ML-KEM-1024, ML-DSA-87, LMS/XMSS/SLH-DSA readiness)",
            "Verified CBOM and independent technical audit across prime and sub-tier contractors",
            "Zero-trust identity & cross-domain VPN PQC upgrade timeline verification",
        ],
        "supplier_categories": [
            _cat("defence_contractor", "Prime / Sub-tier Contractor", 5, 30, "Handles controlled defence designs and mission integration."),
            _cat("tactical_comms", "Tactical & Secure Comms", 5, 30, "Provides encrypted radio, satellite, and cross-domain links."),
            _cat("equipment_manufacturer", "Hardware & Ruggedised Systems", 5, 25, "Embeds cryptographic root-of-trust and secure boot keys."),
            _cat("certificate_authority", "Defence PKI & Root Trust", 5, 30, "Issues machine, device, and personnel credentials."),
            _cat("identity_provider", "Federated Defence Identity", 5, 20, "Authenticates cleared personnel and partner enclaves."),
            _cat("cloud_provider", "Accredited Sovereign Cloud", 5, 25, "Hosts controlled workloads and mission analytics."),
        ],
        "assessment_questions": [
            {"key": "ind_cnsa2_alignment", "label": "Are you tracking alignment with CNSA 2.0 parameter sets (e.g., ML-KEM-1024 / ML-DSA-87)?", "type": "choice", "options": ["yes_active", "planned", "no", "not_applicable"]},
            {"key": "ind_subtier_flowdown", "label": "Do you flow PQC readiness requirements down to your sub-tier hardware/software suppliers?", "type": "choice", "options": ["yes_contractual", "informal", "no"]},
        ],
    },
    "telecommunications": {
        "key": "telecommunications",
        "label": "Telecommunications",
        "summary": "Core network carriers, 5G/SIM identity providers, submarine/backhaul operators, BGP/RPKI infrastructure, and roaming clearinghouses.",
        "impact_explanation": "Telecom carriers transport encrypted traffic for millions of downstream enterprises. Weaknesses in 5G SUPI/SIM cryptography, IPsec backhaul, or carrier PKI expose both subscriber metadata and enterprise interconnects.",
        "hndl_focus": "Backhaul IPsec tunnels, lawful-intercept archives, SIM/eSIM provisioning keys, and subscriber logs (typically 10–25 years).",
        "criticality_scale": {
            "1": "Low — non-network office or marketing vendors",
            "2": "Moderate — billing support or retail channel apps",
            "3": "Elevated — enterprise portal or OSS/BSS middleware",
            "4": "High — regional fibre transit, roaming hubs, or DNS/CDN",
            "5": "Mission-critical — 5G core, SIM/eSIM provisioning PKI, IPsec/TLS backbone",
        },
        "evidence_priorities": [
            "Backhaul IPsec / TLS hybrid key-exchange capability across core routers and peering nodes",
            "SIM / eSIM provisioning PKI and 3GPP security profile migration plan",
            "Shared network-equipment vendor firmware signing verification",
        ],
        "supplier_categories": [
            _cat("telecom", "Carrier & Transit Provider", 5, 15, "Operates core IPsec/MPLS/optical transport across customer traffic."),
            _cat("network_equipment", "RAN & Core Equipment Vendor", 5, 15, "Supplies routers, base stations, and cryptographic firmware."),
            _cat("sim_provisioning", "SIM / eSIM & Subscriber PKI", 5, 20, "Generates and signs subscriber authentication roots."),
            _cat("identity_provider", "Carrier Identity & Roaming Hub", 4, 10, "Brokers roaming authentication and federated carrier access."),
            _cat("cloud_provider", "Telco NFV / Edge Cloud", 4, 10, "Runs virtualised network functions and edge gateways."),
        ],
        "assessment_questions": [
            {"key": "ind_ipsec_pqc", "label": "Do your core network appliances support PQC-hybrid IKEv2 / IPsec or TLS 1.3 key exchange?", "type": "choice", "options": ["yes_production", "lab_tested", "vendor_roadmap", "no"]},
            {"key": "ind_sim_pki", "label": "Are SIM/eSIM provisioning and network-element certificates included in your CBOM?", "type": "choice", "options": ["yes", "partial", "no"]},
        ],
    },
    "manufacturing": {
        "key": "manufacturing",
        "label": "Manufacturing",
        "summary": "Industrial OT/PLC vendors, MES/ERP software providers, robotics & IoT telemetry, component suppliers, and CAD/CAM platforms.",
        "impact_explanation": "Industrial control equipment stays deployed for 15–25 years, while proprietary CAD designs and supplier quality certificates require long-term authenticity. Legacy OT controllers often lack easy cryptographic agility.",
        "hndl_focus": "Proprietary product blueprints/CAD, OT device certificates, and warranty/quality records (typically 10–25 years).",
        "criticality_scale": {
            "1": "Low — MRO consumables or non-connected suppliers",
            "2": "Moderate — warehouse scheduling or non-production SaaS",
            "3": "Elevated — tier-2 component vendors or shipping integrators",
            "4": "High — MES/ERP platforms, CAD portals, or plant telemetry",
            "5": "Mission-critical — ICS/SCADA/PLC vendors, robotic firmware signing, primary CAD vaults",
        },
        "evidence_priorities": [
            "OT/ICS controller certificate lifetimes and crypto-agility constraints assessment",
            "Encrypted transfer audit for CAD/CAM and supplier quality portals",
            "Code-signing verification for industrial equipment firmware updates",
        ],
        "supplier_categories": [
            _cat("industrial_ot", "ICS / PLC & Robotics Vendor", 5, 20, "Controls shop-floor automation with long hardware replacement cycles."),
            _cat("component_manufacturer", "Precision Component Supplier", 4, 15, "Exchanges proprietary tolerances, CAD files, and signed test certs."),
            _cat("software_vendor", "MES / ERP / PLM Software", 5, 15, "Coordinates factory scheduling and product blueprints."),
            _cat("cloud_provider", "Industrial IoT Cloud", 4, 10, "Ingests plant telemetry and predictive maintenance feeds."),
            _cat("managed_service", "Plant IT / OT Integrator", 3, 7, "Maintains remote access VPNs and plant gateways."),
        ],
        "assessment_questions": [
            {"key": "ind_ot_agility", "label": "Can your deployed OT/PLC or industrial equipment receive cryptographic algorithm updates without hardware replacement?", "type": "choice", "options": ["yes_ota", "requires_maintenance", "hardware_locked", "not_applicable"]},
        ],
    },
    "energy": {
        "key": "energy",
        "label": "Energy & Utilities",
        "summary": "Grid SCADA/OT vendors, smart-metering PKI, pipeline telemetry, substation communications, and energy-trading platforms.",
        "impact_explanation": "Power grids, substations, and smart meters rely on long-lived certificates and remote telemetry links across critical national infrastructure. Weak legacy cryptography creates multi-decade operational and regulatory exposure.",
        "hndl_focus": "Smart-meter PKI (15–25y device lifespans), substation telemetry, and critical infrastructure logs (typically 15–30 years).",
        "criticality_scale": {
            "1": "Low — corporate office or non-grid vendors",
            "2": "Moderate — billing support or customer web portals",
            "3": "Elevated — field-workforce dispatch or regional analytics",
            "4": "High — AMI smart-metering head-end or market settlement",
            "5": "Mission-critical — grid SCADA/EMS, substation protection links, utility PKI",
        },
        "evidence_priorities": [
            "Long-lived field device & smart-meter certificate inventory (15+ year validity checks)",
            "Substation/SCADA remote-access TLS & VPN PQC readiness",
            "N-tier utility telecom & OT software vendor dependency mapping",
        ],
        "supplier_categories": [
            _cat("scada_ot_vendor", "SCADA / Grid Automation Vendor", 5, 25, "Supplies substation and generation control software/telemetry."),
            _cat("metering_pki", "Smart Metering & AMI PKI", 5, 20, "Manages millions of field meter identities over 15–20 year lifespans."),
            _cat("telecom", "Utility Telemetry & WAN", 5, 15, "Carries substation and pipeline control communications."),
            _cat("cloud_provider", "Energy Cloud & Trading", 4, 10, "Hosts grid forecasting, settlement, and customer data."),
            _cat("certificate_authority", "Critical Infrastructure CA", 5, 25, "Issues root and intermediate certificates for grid devices."),
        ],
        "assessment_questions": [
            {"key": "ind_field_cert_years", "label": "What is the maximum validity period (years) of certificates embedded in field meters or substations?", "type": "number"},
        ],
    },
    "logistics": {
        "key": "logistics",
        "label": "Logistics & Supply Chain",
        "summary": "Freight carriers, customs/trade-compliance brokers, warehouse management systems (WMS), GPS/IoT fleet trackers, and port EDI hubs.",
        "impact_explanation": "Global logistics networks connect dozens of carriers, customs brokers, and warehouse hubs through shared EDI/API gateways. Compromised identity or TLS links disrupt physical cargo flows and expose trade-secret manifests.",
        "hndl_focus": "Customs/export declarations, trade manifests, carrier EDI tokens, and fleet telemetry (typically 5–15 years).",
        "criticality_scale": {
            "1": "Low — local office supplies or non-operational vendors",
            "2": "Moderate — non-real-time reporting or back-office vendors",
            "3": "Elevated — regional carrier or last-mile tracking API",
            "4": "High — customs brokerage, cold-chain sensors, or fleet telematics",
            "5": "Mission-critical — core WMS/TMS hub, global EDI gateway, port identity",
        },
        "evidence_priorities": [
            "EDI / AS2 / SFTP / TLS certificate and key-exchange inventory across carrier gateways",
            "Federated identity & API token signing readiness for customs/port portals",
            "Shared TMS/WMS platform concentration mapping",
        ],
        "supplier_categories": [
            _cat("freight_carrier", "Global Freight & Shipping", 4, 7, "Connects cargo telemetry and signed bills of lading."),
            _cat("customs_partner", "Customs & Trade Compliance", 5, 10, "Exchanges regulated import/export manifests and certificates."),
            _cat("warehouse_operator", "WMS & 3PL Warehouse Hub", 5, 7, "Operates core fulfilment and inventory-routing APIs."),
            _cat("edi_gateway", "EDI / Port Integration Hub", 5, 10, "Shared B2B messaging switch connecting many carriers."),
            _cat("cloud_provider", "Logistics Cloud / TMS", 4, 10, "Hosts transport routing and tracking platforms."),
        ],
        "assessment_questions": [
            {"key": "ind_edi_protocols", "label": "Do your EDI / AS2 / SFTP endpoints support modern TLS 1.3 or hybrid key exchange?", "type": "choice", "options": ["yes", "partial", "legacy_only", "unknown"]},
        ],
    },
    "government": {
        "key": "government",
        "label": "Government & Public Sector",
        "summary": "Citizen digital-identity platforms, sovereign cloud providers, national PKI, records archives, and civic service integrators.",
        "impact_explanation": "Citizen identity credentials, tax/justice archives, and national infrastructure registries require 25–75+ years of confidentiality and tamper-proof authenticity, aligning directly with NIST FIPS 203/204/205 migration mandates.",
        "hndl_focus": "Citizen identity, census/tax/judicial archives, and sovereign PKI roots (typically 25–50+ years).",
        "criticality_scale": {
            "1": "Low — non-sensitive public information publishing",
            "2": "Moderate — internal administrative tooling",
            "3": "Elevated — departmental workflow or scheduling systems",
            "4": "High — benefit/tax processing or inter-agency data exchange",
            "5": "Mission-critical — citizen e-ID, sovereign cloud, national PKI, judicial/health archives",
        },
        "evidence_priorities": [
            "NIST FIPS 203 / 204 / 205 readiness roadmap and CBOM verification",
            "Citizen e-ID / OIDC / SAML token signing migration timeline",
            "Long-term archival integrity (SLH-DSA / ML-DSA) assessment",
        ],
        "supplier_categories": [
            _cat("citizen_identity", "Citizen Digital Identity", 5, 30, "Authenticates citizens across public-sector portals."),
            _cat("certificate_authority", "National / Agency PKI", 5, 30, "Anchors e-passports, agency seals, and TLS infrastructure."),
            _cat("cloud_provider", "Accredited Government Cloud", 5, 25, "Hosts sensitive citizen and agency workloads."),
            _cat("software_vendor", "GovTech Case & Records Vendor", 4, 25, "Manages tax, licensing, and long-retention archives."),
            _cat("managed_service", "Public-Sector Managed IT", 4, 10, "Operates shared agency networks and SOC tooling."),
        ],
        "assessment_questions": [
            {"key": "ind_nist_mandate", "label": "Are you tracking statutory national PQC migration milestones (e.g. NIST IR 8547 / CNSA 2.0 / NCSC)?", "type": "choice", "options": ["yes_committed", "in_progress", "no"]},
        ],
    },
    "retail_ecommerce": {
        "key": "retail_ecommerce",
        "label": "Retail & E-commerce",
        "summary": "Checkout & payment gateways, customer identity/loyalty SSO, cloud storefronts, POS networks, and fulfilment partners.",
        "impact_explanation": "Online checkout, tokenised customer profiles, and omnichannel POS networks depend on TLS and payment PKI. Weak third-party gateways or identity providers expose customer data and peak-season revenue continuity.",
        "hndl_focus": "Customer PII, loyalty profiles, payment token vaults, and supply-chain contracts (typically 5–15 years).",
        "criticality_scale": {
            "1": "Low — marketing brochures or non-transactional tooling",
            "2": "Moderate — back-office merchandising or campaign analytics",
            "3": "Elevated — warehouse scanning, inventory feeds, or customer support chat",
            "4": "High — e-commerce storefront, loyalty CRM, or order management",
            "5": "Mission-critical — payment checkout gateway, customer IAM/SSO, POS network core",
        },
        "evidence_priorities": [
            "Checkout & API gateway hybrid TLS (X25519MLKEM768) compatibility testing",
            "Customer SSO & payment-gateway certificate expiry and CBOM verification",
            "Shared storefront / CDN cryptographic library dependency check",
        ],
        "supplier_categories": [
            _cat("payment_gateway", "Checkout & Payment Gateway", 5, 10, "Processes online card, wallet, and POS transactions."),
            _cat("identity_provider", "Customer Identity & Loyalty SSO", 5, 10, "Secures customer logins, OAuth tokens, and profiles."),
            _cat("cloud_provider", "Storefront & CDN Cloud", 5, 7, "Hosts e-commerce traffic and TLS edge termination."),
            _cat("warehouse_operator", "Fulfilment & WMS Partner", 4, 7, "Coordinates inventory allocation and dispatch APIs."),
            _cat("software_vendor", "POS & Commerce Platform", 4, 10, "Supplies point-of-sale and order management stacks."),
        ],
        "assessment_questions": [
            {"key": "ind_checkout_tls", "label": "Are your checkout APIs and CDN edge endpoints tested for PQC hybrid TLS (X25519MLKEM768)?", "type": "choice", "options": ["yes_tested", "planned", "no", "unknown"]},
        ],
    },
    "aerospace_defence": {
        "key": "aerospace_defence",
        "label": "Aerospace & Defence",
        "summary": "Avionics & mission systems, prime defence contractors, tactical comms, ruggedised hardware/HSMs, and multi-decade root PKI.",
        "impact_explanation": "Aerospace and defence platforms stay operational for 25–45 years under nation-state Harvest-Now-Decrypt-Later threats and CNSA 2.0 mandates. Firmware-signing keys, airworthiness logs, and CUI links require multi-decade cryptographic integrity.",
        "hndl_focus": "Controlled technical data (CUI), avionics firmware signing, tactical comms, and airworthiness records (typically 25–50 years).",
        "criticality_scale": {
            "1": "Low — non-engineering commercial office vendors",
            "2": "Moderate — unclassified facility or administrative support",
            "3": "Elevated — sub-tier component suppliers handling controlled specifications",
            "4": "High — PLM/CAD engineering clouds, MRO telemetry, or sovereign identity",
            "5": "Mission-critical — avionics/mission firmware signing, tactical comms, CNSA 2.0 PKI",
        },
        "evidence_priorities": [
            "CNSA 2.0 & FIPS 203/204/205 roadmap (ML-KEM-1024, ML-DSA-87, SLH-DSA/LMS)",
            "Long-lived firmware & part-authenticity signing verification across sub-tier vendors",
            "Independent technical audit & CBOM for tactical/telemetry links",
        ],
        "supplier_categories": [
            _cat("avionics_vendor", "Avionics & Flight Systems", 5, 35, "Delivers mission software and signed firmware over multi-decade lifespans."),
            _cat("defence_contractor", "Prime / Sub-tier Defence Contractor", 5, 30, "Handles controlled designs and mission integration."),
            _cat("tactical_comms", "Tactical & Telemetry Comms", 5, 30, "Operates encrypted satellite, radio, and cross-domain links."),
            _cat("certificate_authority", "Aerospace & Defence Root PKI", 5, 30, "Anchors hardware, software, and personnel trust."),
            _cat("cloud_provider", "Accredited Engineering PLM / Cloud", 5, 25, "Stores propulsion, airframe, and mission blueprints."),
        ],
        "assessment_questions": [
            {"key": "ind_cnsa2_alignment", "label": "Are you tracking alignment with CNSA 2.0 / FIPS 203-205 parameter sets for long-lived systems?", "type": "choice", "options": ["yes_active", "planned", "no", "not_applicable"]},
            {"key": "ind_firmware_lifespan", "label": "What is the expected field service lifetime (years) of firmware or signed hardware you supply?", "type": "number"},
        ],
    },
    "it_technology": {
        "key": "it_technology",
        "label": "IT & Technology",
        "summary": "Cloud platforms, SaaS & developer-tool vendors, CI/CD signing infrastructure, identity providers, and open-source crypto libraries.",
        "impact_explanation": "Technology organisations ship software and APIs downstream to thousands of customers; a single classical signing key, CI/CD artifact signer, or shared TLS library creates broad downstream blast radius.",
        "hndl_focus": "Source code IP, customer tenant secrets, code-signing anchors, and OAuth/OIDC keys (typically 5–15 years).",
        "criticality_scale": {
            "1": "Low — internal productivity SaaS with no production access",
            "2": "Moderate — non-production analytics or developer tooling",
            "3": "Elevated — monitoring, logging, or internal support services",
            "4": "High — production SaaS dependencies, API gateways, or container registries",
            "5": "Mission-critical — cloud/KMS core, CI/CD code-signing PKI, customer SSO, crypto SDKs",
        },
        "evidence_priorities": [
            "Automated CycloneDX CBOM across production microservices and SDK dependencies",
            "CI/CD artifact & container signing roadmap toward ML-DSA (FIPS 204)",
            "Hybrid TLS (X25519MLKEM768) support on public APIs and customer auth endpoints",
        ],
        "supplier_categories": [
            _cat("cloud_provider", "Cloud & Kubernetes Infrastructure", 5, 10, "Hosts production workloads, KMS, and edge TLS."),
            _cat("identity_provider", "SSO & Developer Identity", 5, 10, "Controls workforce and customer OIDC/SAML tokens."),
            _cat("software_vendor", "Crypto SDK & SaaS Dependency", 5, 10, "Provides libraries or APIs embedded across products."),
            _cat("certificate_authority", "Code-Signing & ACME PKI", 5, 15, "Issues TLS, workload mTLS, and release-signing certs."),
            _cat("analytics", "Observability & Telemetry", 3, 5, "Ingests logs, traces, and operational metrics."),
        ],
        "assessment_questions": [
            {"key": "ind_cicd_signing", "label": "Do your CI/CD release and container signing pipelines have a PQC migration plan?", "type": "choice", "options": ["yes_active", "planned", "no", "not_applicable"]},
        ],
    },
    "education": {
        "key": "education",
        "label": "Education",
        "summary": "Student information systems (SIS), research computing clouds, federated campus identity (eduroam/SAML), and LMS vendors.",
        "impact_explanation": "Universities and school systems safeguard lifelong student transcripts, financial aid data, and multi-decade sponsored research IP while relying heavily on federated identity and third-party EdTech SaaS.",
        "hndl_focus": "Lifelong student/alumni transcripts, research IP, and campus identity credentials (typically 15–40 years).",
        "criticality_scale": {
            "1": "Low — campus event or non-sensitive informational apps",
            "2": "Moderate — library catalogues or internal scheduling tools",
            "3": "Elevated — learning management (LMS) plugins or alumni portals",
            "4": "High — research data repositories, LMS core, or financial aid platforms",
            "5": "Mission-critical — Student Information System (SIS), federated campus SSO, research cloud",
        },
        "evidence_priorities": [
            "Federated identity (SAML/OIDC) and campus VPN PQC migration readiness",
            "Student record & sponsored-research archive encryption CBOM verification",
            "EdTech SaaS vendor evidence collection to eliminate blind spots",
        ],
        "supplier_categories": [
            _cat("identity_provider", "Campus & Federated Identity", 5, 15, "Manages student, faculty, and research federation logins."),
            _cat("software_vendor", "SIS / LMS EdTech Vendor", 5, 25, "Stores long-lived academic transcripts and student PII."),
            _cat("cloud_provider", "Research & Campus Cloud", 4, 20, "Hosts university research datasets and digital archives."),
            _cat("telecom", "Campus & NREN Network", 4, 10, "Provides research backbone and campus connectivity."),
            _cat("managed_service", "Managed EdTech & IT Support", 3, 7, "Operates campus endpoints and helpdesk tooling."),
        ],
        "assessment_questions": [
            {"key": "ind_research_data", "label": "Do you process regulated or long-retention research data / student transcripts?", "type": "choice", "options": ["yes_long_term", "yes_standard", "no"]},
        ],
    },
    "custom": {
        "key": "custom",
        "label": "Custom Industry",
        "summary": "Flexible organisation-defined industry profile with custom supplier categories, criticality wording, and HNDL retention guidance.",
        "impact_explanation": "Tailor supplier categories, criticality definitions, and business-impact context to match your organisation's unique operating model while preserving Quantum Nexus's objective cryptographic scoring.",
        "hndl_focus": "Configured per organisation based on your longest-lived confidential records and signing trust anchors.",
        "criticality_scale": copy.deepcopy(DEFAULT_CRITICALITY_SCALE),
        "evidence_priorities": [
            "Cryptographic inventory (CBOM) covering internet-facing and core supplier interfaces",
            "Independent audit or technical scan verification for Tier-1 critical vendors",
            "Documented migration milestones aligned with data protection lifetimes",
        ],
        "supplier_categories": [
            _cat("cloud_provider", "Cloud Provider", 5, 10, "Core cloud hosting and key management."),
            _cat("identity_provider", "Identity Provider", 5, 10, "Authentication and single sign-on."),
            _cat("certificate_authority", "Certificate Authority", 5, 15, "TLS and signing certificates."),
            _cat("software_vendor", "Software Vendor", 4, 7, "Commercial or bespoke application software."),
            _cat("managed_service", "Managed Service", 3, 5, "Outsourced IT or security operations."),
            _cat("data_centre", "Data Centre", 4, 10, "Physical colocation and connectivity."),
        ],
        "assessment_questions": [],
    },
}

ONBOARDING_KEYS = [
    "banking_finance",
    "healthcare",
    "government",
    "telecommunications",
    "manufacturing",
    "energy",
    "retail_ecommerce",
    "aerospace_defence",
    "it_technology",
    "education",
    "custom",
]

STARTER_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "banking_finance": {
        "services": [("Core Digital Banking", 5), ("Payment Clearing & Settlement", 5), ("Customer Identity & Onboarding", 5), ("Regulatory & Risk Reporting", 4)],
        "apps": [("Online & Mobile Banking App", 5, ["Core Digital Banking"]), ("Payment Switch & API Gateway", 5, ["Payment Clearing & Settlement"]), ("Customer IAM Platform", 5, ["Customer Identity & Onboarding"])],
    },
    "healthcare": {
        "services": [("Electronic Patient Records (EPR)", 5), ("Diagnostic Imaging & Lab Exchange", 5), ("Telehealth & Patient Portal", 4), ("Clinical Identity & Access", 5)],
        "apps": [("Core EHR / EPR Platform", 5, ["Electronic Patient Records (EPR)"]), ("PACS & Lab Exchange Gateway", 4, ["Diagnostic Imaging & Lab Exchange"]), ("Clinician SSO & Portal", 5, ["Clinical Identity & Access", "Telehealth & Patient Portal"])],
    },
    "government": {
        "services": [("Citizen Digital Identity", 5), ("Public Records & Tax Archive", 5), ("Inter-Agency Data Exchange", 4)],
        "apps": [("Citizen e-ID Gateway", 5, ["Citizen Digital Identity"]), ("Agency Case & Records System", 5, ["Public Records & Tax Archive"]), ("Secure Exchange Bus", 4, ["Inter-Agency Data Exchange"])],
    },
    "telecommunications": {
        "services": [("Core 5G & Backhaul Transport", 5), ("Subscriber SIM / eSIM Provisioning", 5), ("Enterprise Interconnect & Roaming", 4)],
        "apps": [("Carrier IPsec / TLS Core", 5, ["Core 5G & Backhaul Transport"]), ("eSIM Provisioning PKI", 5, ["Subscriber SIM / eSIM Provisioning"]), ("Roaming & OSS Hub", 4, ["Enterprise Interconnect & Roaming"])],
    },
    "manufacturing": {
        "services": [("Plant Operations & OT Control", 5), ("CAD / PLM Engineering IP Vault", 5), ("Supplier Quality & ERP", 4)],
        "apps": [("MES & Plant Gateway", 5, ["Plant Operations & OT Control"]), ("PLM / CAD Collaboration Portal", 5, ["CAD / PLM Engineering IP Vault"]), ("Enterprise ERP", 4, ["Supplier Quality & ERP"])],
    },
    "energy": {
        "services": [("Grid SCADA & Substation Control", 5), ("Smart Metering & AMI Network", 5), ("Energy Settlement & Forecasting", 4)],
        "apps": [("SCADA Telemetry Core", 5, ["Grid SCADA & Substation Control"]), ("AMI Head-End & Meter PKI", 5, ["Smart Metering & AMI Network"]), ("Market Settlement Platform", 4, ["Energy Settlement & Forecasting"])],
    },
    "retail_ecommerce": {
        "services": [("Online Storefront & Checkout", 5), ("Customer Accounts & Loyalty", 4), ("Omnichannel POS & Fulfilment", 5)],
        "apps": [("Commerce Storefront & API", 5, ["Online Storefront & Checkout"]), ("Customer Identity Vault", 4, ["Customer Accounts & Loyalty"]), ("POS & Order Hub", 5, ["Omnichannel POS & Fulfilment"])],
    },
    "aerospace_defence": {
        "services": [("Avionics & Mission Firmware Integrity", 5), ("Controlled Engineering & CUI Vault", 5), ("Fleet Telemetry & MRO Records", 4)],
        "apps": [("Firmware Signing & Root PKI", 5, ["Avionics & Mission Firmware Integrity"]), ("Accredited PLM / CUI Enclave", 5, ["Controlled Engineering & CUI Vault"]), ("MRO Telemetry Portal", 4, ["Fleet Telemetry & MRO Records"])],
    },
    "it_technology": {
        "services": [("Production SaaS & Public APIs", 5), ("CI/CD & Artifact Signing", 5), ("Customer Tenant Identity", 5)],
        "apps": [("API Gateway & Edge TLS", 5, ["Production SaaS & Public APIs"]), ("Build & Release Signer", 5, ["CI/CD & Artifact Signing"]), ("SSO & Auth Service", 5, ["Customer Tenant Identity"])],
    },
    "education": {
        "services": [("Student Information & Transcripts", 5), ("Campus Federated Identity", 5), ("Research Computing & IP Archive", 4)],
        "apps": [("SIS & Records Platform", 5, ["Student Information & Transcripts"]), ("Campus IdP (SAML/OIDC)", 5, ["Campus Federated Identity"]), ("Research Data Repository", 4, ["Research Computing & IP Archive"])],
    },
    "custom": {
        "services": [("Core Operations", 5), ("Customer & Partner Identity", 5), ("Confidential Records Archive", 4)],
        "apps": [("Primary Application Gateway", 5, ["Core Operations"]), ("Identity & Access Platform", 5, ["Customer & Partner Identity"]), ("Records & Document Store", 4, ["Confidential Records Archive"])],
    },
}

_ALIASES = {
    "financial services": "banking_finance",
    "banking": "banking_finance",
    "banking & financial services": "banking_finance",
    "banking_finance": "banking_finance",
    "healthcare": "healthcare",
    "health": "healthcare",
    "aerospace": "aerospace",
    "defence": "defence",
    "defense": "defence",
    "aerospace & defence": "aerospace_defence",
    "aerospace & defense": "aerospace_defence",
    "aerospace_defence": "aerospace_defence",
    "pharmaceuticals": "pharmaceuticals",
    "pharma": "pharmaceuticals",
    "telecommunications": "telecommunications",
    "telecom": "telecommunications",
    "manufacturing": "manufacturing",
    "energy": "energy",
    "energy & utilities": "energy",
    "utilities": "energy",
    "logistics": "logistics",
    "logistics & supply chain": "logistics",
    "supply chain": "logistics",
    "government": "government",
    "government & public sector": "government",
    "public sector": "government",
    "retail": "retail_ecommerce",
    "retail & e-commerce": "retail_ecommerce",
    "retail_ecommerce": "retail_ecommerce",
    "ecommerce": "retail_ecommerce",
    "it": "it_technology",
    "technology": "it_technology",
    "it & technology": "it_technology",
    "it_technology": "it_technology",
    "education": "education",
    "custom": "custom",
}

ALL_KNOWN_CATEGORIES: set[str] = set(LEGACY_CATEGORIES)
for _ind in INDUSTRIES.values():
    for _c in _ind["supplier_categories"]:
        ALL_KNOWN_CATEGORIES.add(_c["key"])


def resolve_industry_key(value: str | None) -> str:
    if not value:
        return "banking_finance"
    v = value.strip().lower()
    if v in INDUSTRIES:
        return v
    return _ALIASES.get(v, "custom")


def get_industry_template(key_or_name: str | None, override: dict[str, Any] | None = None) -> dict[str, Any]:
    key = resolve_industry_key(key_or_name)
    tpl = copy.deepcopy(INDUSTRIES[key])
    ov = override or {}
    if ov.get("custom_label"):
        tpl["label"] = str(ov["custom_label"])[:120]
    if ov.get("impact_explanation"):
        tpl["impact_explanation"] = str(ov["impact_explanation"])[:1500]
    if ov.get("hndl_focus"):
        tpl["hndl_focus"] = str(ov["hndl_focus"])[:500]
    if isinstance(ov.get("criticality_scale"), dict):
        for k in ("1", "2", "3", "4", "5"):
            if ov["criticality_scale"].get(k):
                tpl["criticality_scale"][k] = str(ov["criticality_scale"][k])[:300]
    if isinstance(ov.get("evidence_priorities"), list) and ov["evidence_priorities"]:
        tpl["evidence_priorities"] = [str(x)[:300] for x in ov["evidence_priorities"][:10]]
    if isinstance(ov.get("custom_categories"), list):
        existing_keys = {c["key"] for c in tpl["supplier_categories"]}
        for item in ov["custom_categories"][:20]:
            if isinstance(item, dict) and item.get("key") and item.get("label"):
                ck = slugify_category(str(item["key"]))
                if ck and ck not in existing_keys:
                    tpl["supplier_categories"].append(
                        _cat(
                            ck,
                            str(item["label"])[:80],
                            max(1, min(5, int(item.get("default_criticality", 3)))),
                            max(1.0, min(100.0, float(item.get("typical_lifetime_years", 7)))),
                            str(item.get("impact_note", ""))[:300],
                        )
                    )
                    existing_keys.add(ck)
    return tpl


def slugify_category(raw: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")
    return s[:50]


def valid_categories_for_org(key_or_name: str | None, override: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    tpl = get_industry_template(key_or_name, override)
    cats = list(tpl["supplier_categories"])
    seen = {c["key"] for c in cats}
    for legacy in LEGACY_CATEGORIES:
        if legacy not in seen:
            cats.append(_cat(legacy, legacy.replace("_", " ").title(), 3, 7, "Core technology or infrastructure partner."))
            seen.add(legacy)
    return cats


def is_allowed_category(category: str, key_or_name: str | None = None, override: dict[str, Any] | None = None) -> bool:
    if category in ALL_KNOWN_CATEGORIES:
        return True
    for c in (override or {}).get("custom_categories", []):
        if isinstance(c, dict) and slugify_category(str(c.get("key", ""))) == category:
            return True
    return False
