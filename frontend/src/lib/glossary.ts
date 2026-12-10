/** Plain-language glossary and interpretation helpers for non-expert users. */

export interface GlossaryEntry {
  key: string;
  label: string;
  short: string;
  plain: string;
  technical: string;
  standard?: string;
}

export const GLOSSARY: Record<string, GlossaryEntry> = {
  rsa: {
    key: "rsa",
    label: "RSA",
    short: "Legacy public-key encryption & signing",
    plain: "A widely used digital lock from the 1970s that protects websites, certificates, and logins. Future quantum computers are expected to break it.",
    technical: "Relies on integer factorisation hardness; vulnerable to Shor's algorithm in polynomial time on a CRQC.",
    standard: "Replace with ML-KEM / ML-DSA",
  },
  ecc: {
    key: "ecc",
    label: "ECC (ECDSA / ECDH)",
    short: "Elliptic-curve cryptography",
    plain: "A faster, modern digital lock used in APIs, mobile apps, and TLS. Like RSA, sufficiently powerful quantum computers could break it.",
    technical: "Elliptic-curve discrete logarithm problem; broken by Shor's algorithm (ECDH key exchange, ECDSA signatures).",
    standard: "Replace with ML-KEM / ML-DSA",
  },
  pqc: {
    key: "pqc",
    label: "Post-Quantum Cryptography (PQC)",
    short: "Quantum-resistant cryptography",
    plain: "Next-generation mathematical locks designed to stay safe against both today's supercomputers and future quantum computers.",
    technical: "Lattice- and hash-based cryptographic algorithms standardised by NIST in August 2024.",
    standard: "NIST FIPS 203, 204, 205",
  },
  ml_kem: {
    key: "ml_kem",
    label: "ML-KEM (Kyber)",
    short: "Quantum-safe key exchange",
    plain: "The new NIST standard for establishing encrypted connections so sensitive traffic cannot be unlocked by future quantum computers.",
    technical: "Module-Lattice-Based Key-Encapsulation Mechanism; often deployed initially as X25519MLKEM768 hybrid TLS.",
    standard: "NIST FIPS 203",
  },
  ml_dsa: {
    key: "ml_dsa",
    label: "ML-DSA (Dilithium)",
    short: "Quantum-safe digital signatures",
    plain: "The new NIST standard for tamper-proof digital signatures used to verify software, certificates, and supplier attestations.",
    technical: "Module-Lattice-Based Digital Signature Algorithm. Quantum Nexus uses ML-DSA-65 (demo Python library) for supplier attestations.",
    standard: "NIST FIPS 204",
  },
  slh_dsa: {
    key: "slh_dsa",
    label: "SLH-DSA (SPHINCS+)",
    short: "Conservative hash-based signatures",
    plain: "A backup quantum-safe signature method built solely on hash functions, suited for long-lived root certificates and firmware.",
    technical: "Stateless Hash-Based Digital Signature Algorithm; slower/larger than ML-DSA with minimal mathematical assumptions.",
    standard: "NIST FIPS 205",
  },
  hndl: {
    key: "hndl",
    label: "Harvest Now, Decrypt Later (HNDL)",
    short: "Data captured today, decrypted in future",
    plain: "Attackers can copy encrypted medical, financial, or defence records today and store them until quantum computers arrive to unlock them.",
    technical: "Threat to confidentiality when migration time (X) + data protection lifetime (Y) exceeds CRQC arrival horizon (Z).",
  },
  cbom: {
    key: "cbom",
    label: "Cryptographic Inventory (CBOM)",
    short: "Bill of cryptographic materials",
    plain: "A structured list of every encryption method, key, and certificate a supplier uses—similar to an ingredient list for security.",
    technical: "CycloneDX 1.6 Cryptographic Bill of Materials (`cryptographic-asset` components) and X.509 certificate inventories.",
    standard: "CycloneDX 1.6",
  },
  blast_radius: {
    key: "blast_radius",
    label: "Blast Radius",
    short: "Downstream business impact reach",
    plain: "Shows how many business services, apps, and partner links could be disrupted or exposed if this supplier has a weakness.",
    technical: "100 × (1 − exp(−Σ(criticality/5 × path_strength × exposure)/5)) along weighted ecosystem dependency paths.",
  },
  confidence_score: {
    key: "confidence_score",
    label: "Confidence Score",
    short: "How trustworthy our evidence is",
    plain: "Measures how complete, fresh, and independently verified our proof is—kept separate from risk so missing data never looks 'safe'.",
    technical: "Weighted combination of evidence strength (noisy-OR), freshness decay (90–400d), scope coverage, completeness, minus contradiction penalties.",
  },
  record_lifetime: {
    key: "record_lifetime",
    label: "Record Lifetime (Mosca X + Y > Z)",
    short: "Urgency based on data lifespan",
    plain: "Compares how long it takes to upgrade (X) plus how long data must stay secret (Y) against when quantum computers may arrive (Z).",
    technical: "Mosca's inequality: if X + Y > Z, HNDL exposure is already active today; Z is a configurable scenario assumption.",
  },
  migration_readiness: {
    key: "migration_readiness",
    label: "Migration Readiness",
    short: "Verified progress toward PQC",
    plain: "Shows whether a supplier has started, is migrating, or has independently proven its upgrade away from vulnerable encryption.",
    technical: "Derived strictly from evidence and asset status rules; self-declarations alone never yield 'Verified Ready'.",
  },
  spof: {
    key: "spof",
    label: "Single Point of Failure (SPOF)",
    short: "No backup supplier path",
    plain: "A critical service depends on this supplier with no backup alternative—if they fail or stall, the service has no fallback.",
    technical: "Critical internal service reachable only via edges marked `redundant = false`.",
  },
  risk_score: {
    key: "risk_score",
    label: "Quantum Risk Score",
    short: "Prioritisation score (0–100)",
    plain: "Combines encryption exposure, business importance, downstream reach, data lifespan, and missing evidence to help rank who to fix first.",
    technical: "Configurable 8-factor weighted score (Quantum Nexus model, not an official NIST formula).",
  },
  shared_dependency: {
    key: "shared_dependency",
    label: "Shared Dependency",
    short: "Concentration risk across suppliers",
    plain: "One underlying vendor (such as a cloud or crypto library) used by many of your suppliers—fixing it protects multiple partners at once.",
    technical: "Upstream node feeding ≥2 suppliers or ≥3 downstream consumers.",
  },
};

export function describeRisk(score: number, category: string): { headline: string; summary: string } {
  if (category === "critical" || score >= 75) {
    return {
      headline: "Critical quantum exposure",
      summary: "Relies heavily on legacy encryption (such as RSA/ECC) or lacks verified proof while supporting high-impact services. Prioritise immediate action.",
    };
  }
  if (category === "high" || score >= 65) {
    return {
      headline: "High cryptographic exposure",
      summary: "Meaningful legacy cryptography exposure or downstream reach. Schedule remediation and verify migration evidence early.",
    };
  }
  if (category === "medium" || score >= 40) {
    return {
      headline: "Moderate exposure",
      summary: "Partial legacy exposure or incomplete evidence. Monitor milestones and collect missing technical verification.",
    };
  }
  return {
    headline: "Lower measured exposure",
    summary: "Lower current risk under configured weights—always check Evidence Confidence to confirm proof is verified and fresh.",
  };
}

export function describeConfidence(score: number, level: string): { headline: string; summary: string } {
  if (level === "high" || score >= 80) {
    return {
      headline: "High evidence reliability",
      summary: "Backed by fresh, independently verified technical evidence and cryptographic inventory with no contradictions.",
    };
  }
  if (level === "medium" || score >= 55) {
    return {
      headline: "Moderate evidence reliability",
      summary: "Some verified material exists, though parts of the scope (such as technical scans or signed plans) may still be missing or ageing.",
    };
  }
  if (level === "low") {
    return {
      headline: "Low evidence reliability",
      summary: "Evidence is sparse, unverified, expired, or contradicts supplier claims. Do not treat low risk as safe without stronger proof.",
    };
  }
  return {
    headline: "Unknown — evidence missing",
    summary: "No valid evidence is on file yet. Quantum Nexus never assumes an unassessed supplier is safe.",
  };
}

export function describeExposure(openVulnerable: number, assetTotal: number): string {
  if (assetTotal === 0) return "Inventory not yet provided — treated conservatively as unverified exposure.";
  if (openVulnerable === 0) return "No open quantum-vulnerable cryptography remaining in recorded assets.";
  const pct = Math.round((100 * openVulnerable) / assetTotal);
  return `${openVulnerable} of ${assetTotal} recorded cryptographic items (${pct}%) still use legacy encryption vulnerable to future quantum computers.`;
}
