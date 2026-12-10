"""Enterprise AI Report Generator (7 AI-grounded report types + PDF/CSV export)."""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engines import finance
from ..engines.industries import get_industry_template
from ..engines.scoring import STATUS_LABELS
from ..models import CryptographicAsset, Evidence, MigrationPlan, Organisation, Supplier
from ..security import Principal
from ..services.ai_orchestrator import VALID_MODES, retrieve_kb
from ..services.ai_providers import synthesise_with_fallback
from ..services.reports import LIMITATIONS

AI_REPORT_TYPES = {
    "quantum_readiness": {
        "title": "Quantum Readiness Assessment Report",
        "description": "End-to-end organisational readiness posture, assessment methodology, risk prioritisation, and evidence reliability.",
        "kb_query": "NIST post-quantum migration roadmap readiness cryptographic inventory",
    },
    "cryptographic_vulnerability": {
        "title": "Cryptographic Vulnerability Report",
        "description": "Detailed exposure breakdown of RSA, ECC, Diffie-Hellman, and HNDL vulnerabilities across recorded assets.",
        "kb_query": "Shor's algorithm RSA ECC vulnerability Grover symmetric AES",
    },
    "supplier_risk": {
        "title": "Supplier Quantum Risk Report",
        "description": "Multi-tier supplier risk ranking, evidence confidence gaps, contradictions, and downstream blast radius.",
        "kb_query": "supply chain third-party risk supplier dependencies confidence",
    },
    "pqc_migration": {
        "title": "PQC Migration Readiness Report",
        "description": "Dependency-aware MILP migration sequencing, engineering effort, and FIPS 203/204/205 transition targets.",
        "kb_query": "FIPS 203 ML-KEM FIPS 204 ML-DSA FIPS 205 SLH-DSA hybrid TLS migration",
    },
    "executive_summary": {
        "title": "Executive Risk Summary",
        "description": "Board-level overview of business criticality, planned vs reactive financial exposure, and top decisions.",
        "kb_query": "CNSA 2.0 quantum readiness board governance priority actions",
    },
    "industry_risk": {
        "title": "Industry-Specific Risk Report",
        "description": "Sector-contextualised analysis aligning core cryptographic findings with industry HNDL horizons and priorities.",
        "kb_query": "sector industry HNDL data lifetime banking healthcare pharmaceuticals aerospace",
    },
    "certificate_asset": {
        "title": "Certificate and Cryptographic Asset Report",
        "description": "Certificate validity, signature algorithms, discovery provenance, and verification status register.",
        "kb_query": "certificate lifecycle management X.509 ML-DSA hybrid",
    },
}


def _money(v: float, cur: str = "USD") -> str:
    return f"{cur} {v:,.0f}"


def generate_ai_report(
    db: Session,
    principal: Principal,
    st,
    report_type: str,
    *,
    mode: str = "executive",
    requested_provider: str | None = None,
) -> dict[str, Any]:
    meta = AI_REPORT_TYPES[report_type]
    mode = mode if mode in VALID_MODES else "executive"
    snap, scores = st.snap, st.scores
    m = st.metrics
    org = db.get(Organisation, principal.organisation_id)
    ind = get_industry_template(org.industry_key if org else None, org.industry_config if org else None)

    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == principal.organisation_id))}
    assets = list(db.scalars(select(CryptographicAsset).where(CryptographicAsset.organisation_id == principal.organisation_id)))
    evs = list(db.scalars(select(Evidence).where(Evidence.organisation_id == principal.organisation_id)))
    plan = db.scalar(select(MigrationPlan).where(MigrationPlan.organisation_id == principal.organisation_id).order_by(MigrationPlan.created_at.desc()))

    ranked = sorted(scores.values(), key=lambda x: -x.risk_score)
    in_scope = sum(1 for x in scores.values() if x.open_vulnerable > 0 or x.asset_total == 0)
    fin = finance.calculate(snap.financial_defaults, m["total_suppliers"], m["open_vulnerable_assets"], in_scope)
    cur = fin["assumptions"]["currency"]

    dist = m.get("risk_distribution") or {}
    verified_facts: list[str] = [
        f"Organisation: {snap.organisation_name} | Sector: {ind['label']} | Data status: {'Explicit DEMO DATA' if snap.is_demo else 'Workspace Production Data'}.",
        f"Assessment coverage: {m['assessed_suppliers']} of {m['total_suppliers']} supplier(s) assessed ({m['assessment_coverage_pct']}%).",
        f"Posture averages: risk {m['avg_risk']}/100, evidence confidence {m['avg_confidence']}/100; {dist.get('critical', 0)} critical and {dist.get('high', 0)} high-risk supplier(s).",
        f"Cryptographic inventory: {len(assets)} total asset(s), {m['open_vulnerable_assets']} open quantum-vulnerable, {m['hndl_sensitive_assets']} HNDL-sensitive.",
    ]
    assumptions: list[str] = [
        f"Financial exposure estimates assume {fin['assumptions']['currency']} baseline incident and remediation parameters in Org Settings.",
        f"Industry context overlays {ind['label']} HNDL horizons ({ind['hndl_focus']}) without altering core cryptographic risk math.",
    ]
    missing_info: list[str] = []
    recommendations: list[str] = []
    tables: list[dict[str, Any]] = []

    if not sups:
        missing_info.append("No suppliers are registered in this workspace yet.")
    if m["unassessed_suppliers"] > 0:
        missing_info.append(f"{m['unassessed_suppliers']} supplier(s) have not been assessed.")
    if not assets:
        missing_info.append("No cryptographic assets or X.509 certificates have been discovered or imported yet.")
    low_conf = [sups[x.supplier_id].name for x in ranked if x.confidence.level in ("low", "unknown") and x.supplier_id in sups]
    if low_conf:
        missing_info.append(f"Low/unknown evidence confidence for {len(low_conf)} supplier(s): {', '.join(low_conf[:5])}.")

    # Build report-type specific tables & findings
    if report_type in {"quantum_readiness", "executive_summary", "industry_risk"}:
        if ranked:
            sup_rows = [["Rank", "Supplier", "Tier", "Status", "Risk Score", "Confidence", "Open Vuln", "Blast Radius"]]
            for idx, sc in enumerate(ranked[:20], 1):
                s = sups.get(sc.supplier_id)
                if not s:
                    continue
                sup_rows.append([
                    str(idx), s.name, str(s.tier), STATUS_LABELS.get(sc.status, sc.status),
                    f"{sc.risk_score} ({sc.risk_category})", f"{sc.confidence.score} ({sc.confidence.level})",
                    str(sc.open_vulnerable), str(sc.blast.score if sc.blast else 0),
                ])
            tables.append({"title": "Top Prioritised Suppliers", "rows": sup_rows})
        fin_rows = [["Scenario", "Total Estimated Exposure"]] + [
            [k.title(), _money(v["total"], cur)] for k, v in fin["scenarios"].items()
        ]
        tables.append({"title": "Financial Exposure Scenarios (Model Estimates)", "rows": fin_rows})
        verified_facts.append(
            f"Scenario estimates ({cur}): planned {_money(fin['scenarios']['planned']['total'], cur)}, "
            f"delayed {_money(fin['scenarios']['delayed']['total'], cur)}, reactive {_money(fin['scenarios']['reactive']['total'], cur)}."
        )

    if report_type in {"cryptographic_vulnerability", "certificate_asset"}:
        vuln_assets = [a for a in assets if a.quantum_vulnerable]
        certs = [a for a in assets if a.asset_type == "certificate"]
        verified_facts.append(f"Certificate register holds {len(certs)} certificate asset(s); {sum(1 for a in vuln_assets if a.migration_status != 'completed')} asset(s) remain unmigrated.")
        asset_rows = [["Supplier", "Asset", "Type", "Algorithm", "Key Bits", "HNDL Years", "Status", "Verification"]]
        target_list = certs if report_type == "certificate_asset" and certs else assets
        for a in sorted(target_list, key=lambda x: (-int(x.quantum_vulnerable), -x.data_lifetime_years))[:40]:
            asset_rows.append([
                sups[a.supplier_id].name if a.supplier_id in sups else "",
                a.asset_name, a.asset_type, a.algorithm, str(a.key_size or "N/A"),
                f"{a.data_lifetime_years:g}", a.migration_status, a.verification_status,
            ])
        if len(asset_rows) > 1:
            tables.append({"title": "Cryptographic & Certificate Inventory", "rows": asset_rows})
        else:
            missing_info.append("No matching certificate or cryptographic inventory records available for tabular breakdown.")

    if report_type == "supplier_risk":
        sup_rows = [["Supplier", "Category", "Criticality", "Risk Score", "Confidence", "Missing Scopes", "Top Action"]]
        for sc in ranked[:30]:
            s = sups.get(sc.supplier_id)
            if not s:
                continue
            sup_rows.append([
                s.name, s.category, f"{s.criticality}/5", f"{sc.risk_score} ({sc.risk_category})",
                f"{sc.confidence.score} ({sc.confidence.level})",
                ", ".join(sc.confidence.missing_scope) or "None",
                sc.recommended_actions[0] if sc.recommended_actions else "Review",
            ])
        if len(sup_rows) > 1:
            tables.append({"title": "Supplier Risk & Evidence Register", "rows": sup_rows})
        ev_rows = [["Supplier", "Evidence Title", "Type", "Source", "Verification", "Claims PQC"]]
        for e in evs[:30]:
            ev_rows.append([
                sups[e.supplier_id].name if e.supplier_id in sups else "",
                e.title, e.evidence_type, e.source, e.verification_status, "Yes" if e.claims_pqc_ready else "No",
            ])
        if len(ev_rows) > 1:
            tables.append({"title": "Evidence Register", "rows": ev_rows})

    if report_type == "pqc_migration":
        if plan:
            verified_facts.append(
                f"Active migration plan '{plan.name}' ({plan.solver} solver): residual risk {plan.residual_risk}%, estimated effort {plan.total_effort:.0f} h, estimated cost {_money(plan.total_estimated_cost, cur)}."
            )
            plan_rows = [["Month", "Supplier", "Work Package", "Risk Reduced", "Effort (h)", "Depends On"]]
            for p in plan.timeline[:35]:
                plan_rows.append([
                    str(p.get("month") or "Deferred"), p.get("supplier_name", ""), p.get("name", ""),
                    f"{p.get('risk', 0):.1f}", f"{p.get('effort', 0):.0f}", ", ".join(p.get("depends_on") or []) or "—",
                ])
            if len(plan_rows) > 1:
                tables.append({"title": f"Migration Schedule ({plan.name})", "rows": plan_rows})
        else:
            missing_info.append("No saved MILP migration plan exists yet for this workspace.")
            assumptions.append("Without a generated MILP plan, recommendations fall back to direct supplier risk ranking.")

    # Populate recommendations grounded in actual gaps
    if ranked and ranked[0].recommended_actions:
        recommendations.append(f"Priority #1 ({sups[ranked[0].supplier_id].name}): {ranked[0].recommended_actions[0]}")
    if m["hndl_sensitive_assets"] > 0:
        recommendations.append(f"Accelerate NIST FIPS 203 (ML-KEM) hybrid key-exchange on {m['hndl_sensitive_assets']} HNDL-sensitive asset(s).")
    if m["suppliers_incomplete_evidence"] > 0:
        recommendations.append(f"Upgrade self-reported or missing proof on {m['suppliers_incomplete_evidence']} supplier(s) via CBOM/X.509 uploads.")
    if not plan and sups:
        recommendations.append("Generate a dependency-aware MILP migration plan in Upgrade Priorities.")
    if not recommendations:
        recommendations.append("Complete initial supplier onboarding and document discovery in Document Intelligence to unlock tailored remediation.")

    kb_hits = retrieve_kb(db, principal.organisation_id, f"{meta['kb_query']} {ind['label']}", top_k=4)
    citations = [
        {
            "title": k.title,
            "publisher": k.publisher,
            "publication_date": k.publication_date,
            "version": k.version,
            "source_url": k.source_url,
            "section": k.section,
        }
        for k in kb_hits
    ]

    det_analysis = (
        f"Overview ({mode.title()} Perspective): Based solely on verified Quantum Nexus records for {snap.organisation_name} "
        f"({ind['label']}), the ecosystem currently spans {m['total_suppliers']} supplier(s) and {len(assets)} cryptographic asset(s), "
        f"with an average configurable risk score of {m['avg_risk']}/100 and average evidence confidence of {m['avg_confidence']}/100. "
        + (
            f"The highest-ranked risk exposure resides with {sups[ranked[0].supplier_id].name} ({ranked[0].risk_score}/100, {ranked[0].risk_category}). "
            if ranked and ranked[0].supplier_id in sups
            else "No suppliers are scored yet. "
        )
        + (
            f"Key data gaps remain: {missing_info[0]} "
            if missing_info
            else "Primary evidence and inventory indicators are populated, though external verification should continue."
        )
    )

    system_prompt = (
        f"You are writing the AI Analysis narrative for a Quantum Nexus '{meta['title']}' in {mode.upper()} mode.\n"
        "Use ONLY the verified facts, tables, missing_info, assumptions, recommendations, and KB citations below.\n"
        "Write 2 concise, enterprise-grade paragraphs summarising exposure, evidence reliability, and priority actions without inventing any numbers."
    )
    ai_res = synthesise_with_fallback(
        db=db,
        org_id=principal.organisation_id,
        user_id=principal.user.id,
        feature=f"report:{report_type}",
        system=system_prompt,
        prompt=json.dumps({
            "report_type": meta["title"],
            "organisation": snap.organisation_name,
            "industry": ind["label"],
            "verified_facts": verified_facts,
            "missing_info": missing_info,
            "recommendations": recommendations,
            "kb_sources": citations,
        }),
        deterministic_text=det_analysis,
        requested_provider=requested_provider,
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return {
        "report_type": report_type,
        "title": meta["title"],
        "organisation": snap.organisation_name,
        "industry": ind["label"],
        "generated_at": now_iso,
        "report_version": "1.0",
        "mode": mode,
        "provider": ai_res.provider,
        "model": ai_res.model,
        "used_fallback": ai_res.used_fallback,
        "data_source": (
            "EXPLICIT DEMO DATA — fictional Apex National Bank demonstration ecosystem."
            if snap.is_demo
            else f"Workspace database records for {snap.organisation_name} (authoritative platform state)."
        ),
        "methodology": f"Configurable Quantum Nexus scoring & confidence engines combined with {ind['label']} context and NIST/CISA/NSA PQC RAG references.",
        "verified_facts": verified_facts,
        "ai_analysis": ai_res.text,
        "assumptions": assumptions,
        "recommendations": recommendations,
        "missing_info": missing_info,
        "limitations": LIMITATIONS,
        "citations": citations,
        "tables": tables,
    }


def render_ai_report_pdf(rep: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    tables = rep.get("tables") or []
    wide = any(len(t["rows"][0]) > 6 for t in tables if t.get("rows"))
    pagesize = landscape(A4) if wide else A4
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=rep["title"],
        author="Quantum Nexus",
    )
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=colors.HexColor("#0B3B8C"), fontSize=17)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor("#0B3B8C"), fontSize=11.5, spaceBefore=8)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12.5, alignment=TA_LEFT)
    small = ParagraphStyle("s", parent=body, fontSize=7.8, leading=10)
    warn = ParagraphStyle("w", parent=body, textColor=colors.HexColor("#9A3412"), fontSize=8.5)

    story: list[Any] = [
        Paragraph("QUANTUM NEXUS — ENTERPRISE PQC INTELLIGENCE", ParagraphStyle("brand", parent=body, textColor=colors.HexColor("#0891B2"), fontSize=8.5)),
        Paragraph(xml_escape(rep["title"]), h1),
        Paragraph(
            f"<b>Organisation:</b> {xml_escape(rep['organisation'])} &nbsp;|&nbsp; <b>Industry:</b> {xml_escape(rep['industry'])} &nbsp;|&nbsp; "
            f"<b>Generated:</b> {xml_escape(rep['generated_at'])} &nbsp;|&nbsp; <b>Version:</b> {xml_escape(rep.get('report_version', '1.0'))}",
            body,
        ),
        Paragraph(
            f"<b>Synthesis Mode / Engine:</b> {xml_escape(rep.get('mode', 'executive').title())} ({xml_escape(rep.get('provider', 'deterministic'))} / {xml_escape(rep.get('model', ''))})",
            small,
        ),
        Paragraph(f"<b>Data Source:</b> {xml_escape(rep['data_source'])}", warn),
        Spacer(1, 5),
        Paragraph("Assessment Methodology", h2),
        Paragraph(xml_escape(rep.get("methodology", "")), small),
        Paragraph("Verified Organisational Facts", h2),
    ]
    for item in rep.get("verified_facts", []):
        story.append(Paragraph(f"• {xml_escape(str(item))}", body))

    story.append(Paragraph("AI-Generated Analytical Synthesis (Strictly Grounded)", h2))
    story.append(Paragraph(xml_escape(rep.get("ai_analysis", "")).replace("\n", "<br/>"), body))

    for tbl in tables:
        rows = tbl.get("rows") or []
        if len(rows) < 2:
            continue
        story.append(Paragraph(xml_escape(tbl["title"]), h2))
        data = [[Paragraph(xml_escape(str(c)), small) for c in r] for r in rows]
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.extend([t, Spacer(1, 4)])

    for head, key in (
        ("Missing Information & Evidence Gaps", "missing_info"),
        ("Recommended Actions", "recommendations"),
        ("Assumptions", "assumptions"),
        ("Data Limitations", "limitations"),
    ):
        items = rep.get(key) or []
        if items:
            story.append(Paragraph(head, h2))
            for s in items:
                story.append(Paragraph(f"• {xml_escape(str(s))}", small if key in {"assumptions", "limitations"} else body))

    cites = rep.get("citations") or []
    if cites:
        story.append(Paragraph("Authoritative Knowledge References", h2))
        for c in cites:
            story.append(Paragraph(f"• {xml_escape(c['title'])} ({xml_escape(c['publisher'])}, v{xml_escape(c['version'])}) — {xml_escape(c['section'])} [{xml_escape(c['source_url'])}]", small))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(14 * mm, 8 * mm, f"Quantum Nexus — {rep['organisation']} — {rep['title']} (v{rep.get('report_version', '1.0')})")
        canvas.drawRightString(pagesize[0] - 14 * mm, 8 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def render_ai_report_csv(rep: dict[str, Any]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Report Title", rep["title"]])
    w.writerow(["Organisation", rep["organisation"]])
    w.writerow(["Industry", rep["industry"]])
    w.writerow(["Generated At", rep["generated_at"]])
    w.writerow(["Report Version", rep.get("report_version", "1.0")])
    w.writerow(["Mode / Provider", f"{rep.get('mode', '')} / {rep.get('provider', '')}"])
    w.writerow(["Data Source", rep["data_source"]])
    w.writerow([])
    for head, key in (
        ("Verified Facts", "verified_facts"),
        ("Missing Information", "missing_info"),
        ("Recommendations", "recommendations"),
        ("Assumptions", "assumptions"),
        ("Limitations", "limitations"),
    ):
        items = rep.get(key) or []
        if items:
            w.writerow([head])
            for x in items:
                w.writerow([x])
            w.writerow([])
    w.writerow(["AI Analysis"])
    w.writerow([rep.get("ai_analysis", "")])
    w.writerow([])
    for tbl in rep.get("tables") or []:
        w.writerow([tbl["title"]])
        for r in tbl.get("rows") or []:
            w.writerow(r)
        w.writerow([])
    if rep.get("citations"):
        w.writerow(["Authoritative References", "Publisher", "Version", "Section", "URL"])
        for c in rep["citations"]:
            w.writerow([c["title"], c["publisher"], c["version"], c["section"], c["source_url"]])
    return buf.getvalue().encode("utf-8")
