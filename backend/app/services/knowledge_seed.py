"""Authoritative PQC, standards, and sector knowledge ingestion for the RAG database."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..engines.rag import build_sparse_vector, chunk_text, extract_keywords
from ..models import RagChunk, RagDocument

AUTHORITATIVE_DOCS = [
    {
        "doc_key": "nist-fips-203",
        "title": "FIPS 203: Module-Lattice-Based Key-Encapsulation Mechanism Standard (ML-KEM)",
        "publisher": "National Institute of Standards and Technology (NIST)",
        "publication_date": "2024-08-13",
        "version": "Final",
        "source_url": "https://csrc.nist.gov/pubs/fips/203/final",
        "domain": "standards",
        "last_verified_at": "2026-12-01",
        "sections": [
            (
                "Overview & Parameter Sets",
                "ML-KEM (derived from CRYSTALS-Kyber) is NIST's primary post-quantum key-encapsulation mechanism standardised in FIPS 203 (August 2024). "
                "It replaces vulnerable RSA key transport and ECDH/X25519 key agreement with three parameter sets: ML-KEM-512 (Category 1), ML-KEM-768 (Category 3, recommended baseline), and ML-KEM-1024 (Category 5, CNSA 2.0 alignment).",
            ),
            (
                "Deployment Guidance",
                "Organisations commonly deploy ML-KEM initially in hybrid mode alongside classical X25519 (such as X25519MLKEM768 in TLS 1.3) so confidentiality remains protected by at least the stronger of the two mechanisms during transition.",
            ),
        ],
    },
    {
        "doc_key": "nist-fips-204",
        "title": "FIPS 204: Module-Lattice-Based Digital Signature Standard (ML-DSA)",
        "publisher": "National Institute of Standards and Technology (NIST)",
        "publication_date": "2024-08-13",
        "version": "Final",
        "source_url": "https://csrc.nist.gov/pubs/fips/204/final",
        "domain": "standards",
        "last_verified_at": "2026-12-01",
        "sections": [
            (
                "Overview & Parameter Sets",
                "ML-DSA (derived from CRYSTALS-Dilithium) is NIST's primary general-purpose post-quantum digital signature standard in FIPS 204. "
                "Parameter sets include ML-DSA-44 (Category 2), ML-DSA-65 (Category 3), and ML-DSA-87 (Category 5). It replaces RSA, ECDSA, and EdDSA for certificates, code signing, API tokens, and supplier attestations.",
            ),
            (
                "Signature Size & Compatibility",
                "ML-DSA public keys and signatures are significantly larger than ECDSA (roughly 2.4–4.6 KB signatures), requiring certificate-chain, HSM firmware, and TLS handshake fragmentation testing prior to production cutover.",
            ),
        ],
    },
    {
        "doc_key": "nist-fips-205",
        "title": "FIPS 205: Stateless Hash-Based Digital Signature Standard (SLH-DSA)",
        "publisher": "National Institute of Standards and Technology (NIST)",
        "publication_date": "2024-08-13",
        "version": "Final",
        "source_url": "https://csrc.nist.gov/pubs/fips/205/final",
        "domain": "standards",
        "last_verified_at": "2026-12-01",
        "sections": [
            (
                "Hash-Based Conservative Option",
                "SLH-DSA (derived from SPHINCS+) relies solely on the security of cryptographic hash functions (SHA-2 or SHAKE) rather than structured lattice assumptions. "
                "Because its signatures are larger and slower to generate, FIPS 205 is best suited as a conservative backup and for long-lived root Certificate Authorities or firmware trust anchors.",
            ),
        ],
    },
    {
        "doc_key": "nist-ir-8547",
        "title": "NIST IR 8547: Transition to Post-Quantum Cryptography Standards",
        "publisher": "National Institute of Standards and Technology (NIST)",
        "publication_date": "2024-11-12",
        "version": "Initial Public Draft",
        "source_url": "https://csrc.nist.gov/pubs/ir/8547/ipd",
        "domain": "migration_guidance",
        "last_verified_at": "2026-12-01",
        "sections": [
            (
                "Deprecation & Disallowance Horizons",
                "NIST IR 8547 outlines transition timelines for classical asymmetric algorithms (RSA, ECDSA, ECDH, DH, EdDSA): deprecation of 112-bit and 128-bit classical public-key algorithms after 2030 and disallowance after 2035. "
                "Symmetric algorithms (AES-256, SHA-256/384) remain resilient against Grover's algorithm when sufficient key/output lengths are used.",
            ),
        ],
    },
    {
        "doc_key": "nsa-cnsa-2-0",
        "title": "NSA Commercial National Security Algorithm Suite 2.0 (CNSA 2.0)",
        "publisher": "National Security Agency (NSA)",
        "publication_date": "2022-09-07",
        "version": "CNSA 2.0",
        "source_url": "https://media.defense.gov/2022/Sep/07/2003071834/-1/-1/0/CSA_CNSA_2.0_ALGORITHMS_.PDF",
        "domain": "standards",
        "last_verified_at": "2026-12-01",
        "sections": [
            (
                "Algorithm Suite & Transition Milestones",
                "CNSA 2.0 specifies ML-KEM-1024 for key establishment, ML-DSA-87 for signatures, LMS/XMSS for software/firmware signing, AES-256 for symmetric encryption, and SHA-384/SHA-512 for hashing. "
                "Software/firmware signing and web/cloud transitions begin immediately with exclusive CNSA 2.0 targets across national security systems between 2030 and 2033.",
            ),
        ],
    },
    {
        "doc_key": "cisa-quantum-readiness",
        "title": "Quantum-Readiness: Migration to Post-Quantum Cryptography",
        "publisher": "CISA, NSA, and NIST",
        "publication_date": "2023-08-21",
        "version": "Joint Factsheet",
        "source_url": "https://www.cisa.gov/quantum",
        "domain": "migration_guidance",
        "last_verified_at": "2026-12-01",
        "sections": [
            (
                "Cryptographic Inventory & Vendor Engagement",
                "Joint CISA/NSA/NIST guidance advises organisations to build a Cryptographic Bill of Materials (CBOM), prioritise systems protecting long-lived confidential data against Harvest-Now-Decrypt-Later, and engage third-party technology suppliers early regarding PQC roadmaps and cryptographic agility.",
            ),
        ],
    },
    {
        "doc_key": "ietf-tls-hybrid-mlkem",
        "title": "Hybrid Key Exchange in TLS 1.3 (X25519MLKEM768)",
        "publisher": "Internet Engineering Task Force (IETF)",
        "publication_date": "2024-10-01",
        "version": "TLS Working Group Draft",
        "source_url": "https://datatracker.ietf.org/doc/draft-ietf-tls-ecdhe-mlkem/",
        "domain": "protocols",
        "last_verified_at": "2026-12-01",
        "sections": [
            (
                "Hybrid Key Exchange in Practice",
                "Hybrid TLS 1.3 key exchange combines classical ECDHE (X25519) with ML-KEM-768 inside the ClientHello/ServerHello key_share extension. "
                "Organisations must test middleboxes, load balancers, and legacy gateways for larger ClientHello packet tolerance before enabling hybrid groups globally.",
            ),
        ],
    },
    {
        "doc_key": "quantum-threat-foundations",
        "title": "Quantum Threat Model: Shor's Algorithm, Grover's Algorithm, HNDL & Mosca's Inequality",
        "publisher": "Quantum Nexus Curated Cryptography Reference",
        "publication_date": "2025-01-15",
        "version": "1.0",
        "source_url": "https://csrc.nist.gov/projects/post-quantum-cryptography",
        "domain": "foundations",
        "last_verified_at": "2026-12-01",
        "sections": [
            (
                "Shor vs Grover Impact",
                "Shor's algorithm breaks integer factorisation (RSA) and discrete logarithm problems (DH, ECDH, ECDSA, EdDSA) in polynomial time on a sufficiently powerful cryptographically relevant quantum computer (CRQC). "
                "Grover's algorithm provides a quadratic speedup on brute-force search, halving effective symmetric key bit-strength (making AES-128 weaker to ~64-bit quantum security, while AES-256 retains ~128-bit security).",
            ),
            (
                "Harvest Now Decrypt Later & Mosca X+Y>Z",
                "Harvest Now, Decrypt Later (HNDL) means encrypted traffic intercepted today can be stored and decrypted years later once a CRQC exists. "
                "Mosca's inequality states that if migration duration (X) plus data confidentiality lifetime (Y) exceeds the time until CRQC arrival (Z), active exposure exists today.",
            ),
        ],
    },
    {
        "doc_key": "supply-chain-pqc-risk",
        "title": "Multi-Tier Supply Chain & Industry Post-Quantum Risk Profiles",
        "publisher": "Quantum Nexus Sector Guidance (NIST / CISA aligned)",
        "publication_date": "2025-02-01",
        "version": "1.0",
        "source_url": "https://csrc.nist.gov/pubs/sp/800/161/r1/final",
        "domain": "industries",
        "last_verified_at": "2026-12-01",
        "sections": [
            (
                "Third-Party & Shared Dependency Risk",
                "Securing internal infrastructure is insufficient if Tier-1 or Tier-2 suppliers (identity providers, certificate authorities, payment switches, cloud platforms, or shared crypto libraries) still use classical RSA/ECC. "
                "Missing or self-declared supplier evidence must never be treated as 'safe'—evidence confidence must remain separate from readiness claims.",
            ),
            (
                "Sector HNDL Horizons",
                "Healthcare and Pharmaceuticals protect patient records and trial IP requiring 20–50 years of confidentiality. Aerospace, Defence, and Government manage firmware anchors and classified/citizen records spanning 25–50 years. "
                "Banking, Telecommunications, Energy, Manufacturing, Retail, and Education face long-lived PKI anchors, OT equipment lifecycles, and regulated customer records.",
            ),
        ],
    },
]


def ingest_document(
    db: Session,
    *,
    doc_key: str,
    title: str,
    publisher: str,
    publication_date: str,
    version: str,
    source_url: str,
    domain: str,
    last_verified_at: str,
    sections: list[tuple[str, str]],
    organisation_id: int | None = None,
) -> RagDocument:
    existing = db.scalar(
        select(RagDocument).where(RagDocument.doc_key == doc_key, RagDocument.organisation_id == organisation_id)
    )
    if existing:
        db.query(RagChunk).filter(RagChunk.document_id == existing.id).delete()
        doc = existing
        doc.title = title[:255]
        doc.publisher = publisher[:160]
        doc.publication_date = publication_date[:40]
        doc.version = version[:60]
        doc.source_url = source_url[:500]
        doc.domain = domain[:80]
        doc.last_verified_at = last_verified_at[:40]
        doc.ingestion_status = "indexed"
    else:
        doc = RagDocument(
            organisation_id=organisation_id,
            doc_key=doc_key[:120],
            title=title[:255],
            publisher=publisher[:160],
            publication_date=publication_date[:40],
            version=version[:60],
            source_url=source_url[:500],
            domain=domain[:80],
            last_verified_at=last_verified_at[:40],
            ingestion_status="indexed",
            chunk_count=0,
        )
        db.add(doc)
        db.flush()

    idx = 0
    for sec_name, body in sections:
        for ch in chunk_text(body):
            enriched = f"{title}. {sec_name}. {ch}"
            db.add(
                RagChunk(
                    document_id=doc.id,
                    organisation_id=organisation_id,
                    section=sec_name[:200],
                    chunk_index=idx,
                    content=ch,
                    keywords=extract_keywords(enriched),
                    vector=build_sparse_vector(enriched),
                )
            )
            idx += 1
    doc.chunk_count = idx
    return doc


def ensure_knowledge_seeded(db: Session) -> int:
    count = db.scalar(select(func.count(RagDocument.id)).where(RagDocument.organisation_id.is_(None))) or 0
    if count >= len(AUTHORITATIVE_DOCS):
        return count
    for d in AUTHORITATIVE_DOCS:
        ingest_document(
            db,
            doc_key=d["doc_key"],
            title=d["title"],
            publisher=d["publisher"],
            publication_date=d["publication_date"],
            version=d["version"],
            source_url=d["source_url"],
            domain=d["domain"],
            last_verified_at=d["last_verified_at"],
            sections=d["sections"],
            organisation_id=None,
        )
    db.flush()
    return len(AUTHORITATIVE_DOCS)
