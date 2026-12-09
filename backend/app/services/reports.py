"""Report generation (PDF via ReportLab, CSV via csv module)."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engines import finance
from ..engines.scoring import STATUS_LABELS
from ..models import CryptographicAsset, Evidence, MigrationPlan, Supplier
from .pipeline import get_state

REPORT_TYPES = {
    "executive": "Executive Quantum Readiness Report",
    "supplier_assessment": "Supplier Assessment Report",
    "passport": "Supplier Quantum Passport",
    "asset_inventory": "Cryptographic Asset Inventory",
    "network_risk": "Supplier Network Risk Report",
    "financial": "Financial Exposure Report",
    "migration_roadmap": "Migration Roadmap",
    "evidence": "Evidence and Verification Report",
}

LIMITATIONS = [
    "Scores are produced by configurable Quantum Nexus models (risk, confidence, blast radius, Mosca urgency). They are not official NIST or regulatory formulas.",
    "Confidence reflects the quality of available evidence; it is not a guarantee of supplier security.",
    "Mosca's Z (time to a cryptographically relevant quantum computer) is a scenario assumption, not a prediction.",
    "Financial figures are scenario estimates driven by editable assumptions; they are not forecasts, benchmarks or guaranteed savings.",
    "ML-DSA signatures on attestations prove origin and integrity, not the truth of the attested claims.",
]


def _money(v, cur="USD"):
    return f"{cur} {v:,.0f}"


def build(db: Session, org_id: int, rtype: str, supplier_id: int | None = None) -> dict:
    st = get_state(db, org_id)
    snap, scores, m = st.snap, st.scores, st.metrics
    sups = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.organisation_id == org_id))}
    data_source = "SYNTHETIC DEMONSTRATION DATA — fictional organisation and suppliers; simulated results are labelled." if snap.is_demo else "Workspace data as recorded in Quantum Nexus."
    ranked = sorted(scores.values(), key=lambda s: -s.risk_score)
    rep = {
        "title": REPORT_TYPES[rtype],
        "organisation": snap.organisation_name,
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "data_source": data_source,
        "scope": f"{m['total_suppliers']} suppliers across {m['supplier_tiers']} tiers; {m['crypto_assets']} cryptographic assets.",
        "summary": [],
        "tables": [],
        "findings": [],
        "actions": [],
        "assumptions": [],
        "limitations": LIMITATIONS,
        "csv": [],
    }
    risk_summary = (f"Average ecosystem risk {m['avg_risk']}/100. Risk distribution: {m['risk_distribution']['critical']} critical, {m['risk_distribution']['high']} high, "
                    f"{m['risk_distribution']['medium']} medium, {m['risk_distribution']['low']} low.")
    conf_summary = f"Average evidence confidence {m['avg_confidence']}/100; {m['suppliers_incomplete_evidence']} suppliers have low or unknown confidence."
    rep["summary"] = [risk_summary, conf_summary]
    rep["assumptions"] = [f"Risk weights: {', '.join(f'{k}={v}' for k, v in snap.risk_weights.items())}",
                          f"Mosca scenario: {snap.lifetime_scenario['active']} (Z = {snap.lifetime_scenario['scenarios'][snap.lifetime_scenario['active']]['z_years']} years)"]

    if rtype == "executive":
        rep["summary"] += [
            f"{m['assessed_suppliers']} of {m['total_suppliers']} suppliers assessed ({m['assessment_coverage_pct']}% coverage).",
            f"{m['open_vulnerable_assets']} open quantum-vulnerable assets; migration progress {m['migration_progress_pct']}%.",
            f"{m['high_risk_dependencies']} high-risk supplier dependencies potentially affect {m['critical_downstream_services']} critical downstream services/applications.",
        ]
        rows = [["Rank", "Supplier", "Tier", "Risk", "Category", "Confidence", "Status"]]
        for i, sc in enumerate(ranked[:15], 1):
            s = sups[sc.supplier_id]
            rows.append([i, s.name, s.tier, sc.risk_score, sc.risk_category, f"{sc.confidence.score} ({sc.confidence.level})", STATUS_LABELS[sc.status]])
        rep["tables"].append(("Top 15 suppliers by risk", rows))
        in_scope = sum(1 for x in scores.values() if x.open_vulnerable > 0 or x.asset_total == 0)
        fin = finance.calculate(snap.financial_defaults, m["total_suppliers"], m["open_vulnerable_assets"], in_scope)
        rep["tables"].append(("Financial exposure scenarios (estimates)", [["Scenario", "Estimated total"]] + [[v["label"], _money(v["total"])] for v in fin["scenarios"].values()]))
        rep["findings"] = [sups[sc.supplier_id].name + ": " + sc.explanation for sc in ranked[:5]]
        rep["actions"] = [f"{sups[sc.supplier_id].name}: {sc.recommended_actions[0]}" for sc in ranked[:6] if sc.recommended_actions]
        rep["csv"] = rows
    elif rtype in ("supplier_assessment",):
        rows = [["Supplier", "Tier", "Criticality", "Status", "Risk", "Category", "Confidence", "Conf. level", "Readiness %", "Migration %", "Open vulnerable", "Last assessed", "Next assessment"]]
        for sc in ranked:
            s = sups[sc.supplier_id]
            rows.append([s.name, s.tier, s.criticality, STATUS_LABELS[sc.status], sc.risk_score, sc.risk_category, sc.confidence.score, sc.confidence.level,
                         sc.readiness_score, sc.migration_progress, sc.open_vulnerable, s.last_assessed_at.date().isoformat() if s.last_assessed_at else "",
                         s.next_assessment_at.date().isoformat() if s.next_assessment_at else ""])
        rep["tables"].append(("All suppliers", rows))
        rep["csv"] = rows
        rep["findings"] = [f"{m['unassessed_suppliers']} suppliers not yet assessed.", f"Status distribution: {', '.join(f'{STATUS_LABELS[k]}: {v}' for k, v in m['status_distribution'].items())}"]
        rep["actions"] = ["Invite unassessed high-criticality suppliers to the readiness questionnaire.", "Request independent evidence where confidence is low."]
    elif rtype == "passport":
        if not supplier_id or supplier_id not in scores:
            raise ValueError("supplier_id required for passport report")
        s, sc = sups[supplier_id], scores[supplier_id]
        rep["title"] = f"Supplier Quantum Passport — {s.name}"
        rep["scope"] = f"Supplier {s.name} (Tier {s.tier}, criticality {s.criticality}/5)."
        rep["summary"] = [sc.explanation, f"Status: {STATUS_LABELS[sc.status]}. Confidence {sc.confidence.score} ({sc.confidence.level}).",
                          f"Readiness {sc.readiness_score}%; migration progress {sc.migration_progress}%; {sc.open_vulnerable} open vulnerable of {sc.asset_total} assets.",
                          f"Record lifetime: {sc.lifetime.reason}"]
        rep["tables"].append(("Risk factors", [["Factor", "Value", "Weight", "Contribution", "Note"]] + [[f["label"], f["value"], f["weight"], f["contribution"], f["note"]] for f in sc.factors]))
        rep["tables"].append(("Evidence contributions", [["Evidence", "Type", "Status", "Verification", "Freshness", "Strength"]] +
                              [[c.title, c.evidence_type, c.status, c.verification_status, c.freshness, c.strength] for c in sc.confidence.contributions]))
        if sc.blast:
            rep["findings"].append(f"Blast radius {sc.blast.score}/100 reaching {len(sc.blast.affected_services)} business services: " + ", ".join(snap.nodes[n].name for n in sc.blast.affected_services[:10]))
        rep["findings"] += sc.confidence.contradictions
        rep["actions"] = sc.recommended_actions
        assets = db.scalars(select(CryptographicAsset).where(CryptographicAsset.supplier_id == supplier_id))
        rep["csv"] = [["Asset", "Type", "Algorithm", "Key size", "Usage", "Exposure", "Migration status", "Source"]] + [
            [a.asset_name, a.asset_type, a.algorithm, a.key_size or "", a.usage, a.exposure, a.migration_status, a.discovery_source] for a in assets]
        rep["tables"].append(("Cryptographic inventory", rep["csv"][:41]))
    elif rtype == "asset_inventory":
        rows = [["Supplier", "Asset", "Type", "Algorithm", "Key size", "Usage", "Exposure", "Quantum-vulnerable", "Migration status", "Discovery source", "Verification", "Data lifetime (y)"]]
        for a, n in db.execute(select(CryptographicAsset, Supplier.name).join(Supplier).where(CryptographicAsset.organisation_id == org_id).order_by(Supplier.name, CryptographicAsset.id)).all():
            rows.append([n, a.asset_name, a.asset_type, a.algorithm, a.key_size or "", a.usage, a.exposure, "yes" if a.quantum_vulnerable else "no", a.migration_status, a.discovery_source, a.verification_status, a.data_lifetime_years])
        rep["csv"] = rows
        alg: dict[str, int] = {}
        for r in rows[1:]:
            alg[r[3]] = alg.get(r[3], 0) + 1
        rep["tables"].append(("Algorithms", [["Algorithm", "Count"]] + sorted([[k, v] for k, v in alg.items()], key=lambda x: -x[1])))
        rep["tables"].append(("Inventory sample (first 60 rows; full list in CSV export)", rows[:61]))
        rep["findings"] = [f"{m['rsa_ecc_assets']} RSA/ECC/DH-based assets identified; {m['open_vulnerable_assets']} remain unmigrated.",
                           "Discovery sources ending in '_demo' are synthetic demonstration records, not real scans."]
    elif rtype == "network_risk":
        rows = [["Supplier", "Blast radius", "Services reached", "Applications reached", "Single point of failure for", "Risk"]]
        for sc in sorted(scores.values(), key=lambda s: -(s.blast.score if s.blast else 0))[:40]:
            if not sc.blast:
                continue
            rows.append([sups[sc.supplier_id].name, sc.blast.score, len(sc.blast.affected_services), len(sc.blast.affected_applications), len(sc.blast.spof_for), sc.risk_score])
        rep["tables"].append(("Suppliers by blast radius", rows))
        rep["csv"] = rows
        rep["summary"].append(f"{m['shared_dependencies']} shared supplier dependencies (concentration risk); graph of {m['graph_nodes']} entities and {m['graph_edges']} relationships.")
        rep["assumptions"].append("Blast radius = 100 x (1 - exp(-sum(criticality/5 x path strength x exposure)/k)); proposed configurable model.")
    elif rtype == "financial":
        in_scope = sum(1 for x in scores.values() if x.open_vulnerable > 0 or x.asset_total == 0)
        fin = finance.calculate(snap.financial_defaults, m["total_suppliers"], m["open_vulnerable_assets"], in_scope)
        cur = fin["assumptions"]["currency"]
        keys = list(next(iter(fin["scenarios"].values()))["breakdown"].keys())
        rows = [["Cost component"] + [v["label"] for v in fin["scenarios"].values()]]
        for k in keys:
            rows.append([k.replace("_", " ")] + [_money(v["breakdown"][k], cur) for v in fin["scenarios"].values()])
        rows.append(["TOTAL"] + [_money(v["total"], cur) for v in fin["scenarios"].values()])
        rep["tables"].append(("Scenario comparison", rows))
        rep["csv"] = [["component"] + list(fin["scenarios"].keys())] + [[k] + [v["breakdown"][k] for v in fin["scenarios"].values()] for k in keys] + [["total"] + [v["total"] for v in fin["scenarios"].values()]]
        rep["assumptions"] += [f"{k}: {v}" for k, v in fin["assumptions"].items() if k != "scenarios"] + fin["notes"]
        rep["findings"] = [c["statement"] for c in fin["comparisons"].values()]
    elif rtype == "migration_roadmap":
        plan = db.scalar(select(MigrationPlan).where(MigrationPlan.organisation_id == org_id).order_by(MigrationPlan.created_at.desc()))
        if not plan:
            raise ValueError("No migration plan generated yet")
        rep["summary"] += [f"Plan '{plan.name}' ({plan.status}); solver: {plan.solver} — {plan.solver_status}.",
                           f"Scheduled effort {plan.total_effort:,.0f} h; estimated cost {_money(plan.total_estimated_cost)}; residual risk at horizon {plan.residual_risk}%.",
                           f"Optimised vs FCFS risk-exposure (risk x months): {plan.baseline_comparison['milp']['risk_exposure_months']:,} vs {plan.baseline_comparison['fcfs']['risk_exposure_months']:,}."]
        rows = [["Wave", "Start", "End", "Effort (h)", "Capacity (h)", "Cost", "Risk reduction"]] + [
            [w.wave_number, w.start_date.isoformat(), w.end_date.isoformat(), w.used_effort, w.capacity, _money(w.estimated_cost), w.risk_reduction] for w in plan.waves]
        rep["tables"].append(("Migration waves", rows))
        trows = [["Month", "Package", "Effort (h)", "Cost", "Risk reduction", "Depends on", "Deadline month", "Status"]] + [
            [t.period or "unscheduled", t.package_name, t.effort_hours, _money(t.cost), t.risk_reduction, ", ".join(t.depends_on), t.deadline_period or "", t.status] for t in plan.tasks]
        rep["tables"].append(("Work packages", trows[:70]))
        rep["csv"] = trows
        rep["assumptions"] += [f"{k}: {v}" for k, v in plan.scenario.items()]
        rep["limitations"] = LIMITATIONS + ["Classical MILP optimisation (HiGHS); no quantum advantage is claimed. QpiAI Opt integration not available."]
    elif rtype == "evidence":
        rows = [["Supplier", "Evidence", "Type", "Source", "Verification", "Issued", "Expires", "Contribution", "Contradiction", "SHA-256"]]
        for e, n in db.execute(select(Evidence, Supplier.name).join(Supplier).where(Evidence.organisation_id == org_id).order_by(Supplier.name)).all():
            rows.append([n, e.title, e.evidence_type, e.source, e.verification_status, e.issued_at.date().isoformat(), e.expires_at.date().isoformat() if e.expires_at else "",
                         e.confidence_contribution, "yes" if e.contradiction else "", (e.file_sha256 or "")[:16]])
        rep["csv"] = rows
        rep["tables"].append(("Evidence register (first 60; full list in CSV)", rows[:61]))
        rep["findings"] = [f"Confidence distribution: {m['confidence_distribution']}"]
    else:
        raise ValueError("Unknown report type")
    if not rep["actions"]:
        rep["actions"] = [f"{sups[sc.supplier_id].name}: {sc.recommended_actions[0]}" for sc in ranked[:5] if sc.recommended_actions]
    return rep


def to_csv(rep: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow([f"# {rep['title']} — {rep['organisation']} — {rep['date']}"])
    w.writerow([f"# Data source: {rep['data_source']}"])
    for row in rep["csv"]:
        w.writerow(row)
    return out.getvalue()


def to_pdf(rep: dict) -> bytes:
    buf = io.BytesIO()
    wide = any(len(t[1][0]) > 7 for t in rep["tables"] if t[1])
    pagesize = landscape(A4) if wide else A4
    doc = SimpleDocTemplate(buf, pagesize=pagesize, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm, title=rep["title"], author="Quantum Nexus")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=colors.HexColor("#0B3B8C"), fontSize=18)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor("#0B3B8C"), fontSize=12, spaceBefore=8)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12, alignment=TA_LEFT)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=9.5)
    warn = ParagraphStyle("w", parent=body, textColor=colors.HexColor("#9A3412"))
    story = [Paragraph("QUANTUM NEXUS", ParagraphStyle("brand", parent=body, textColor=colors.HexColor("#0891B2"), fontSize=9)),
             Paragraph(rep["title"], h1),
             Paragraph(f"<b>Organisation:</b> {rep['organisation']} &nbsp; <b>Date:</b> {rep['date']}", body),
             Paragraph(f"<b>Assessment scope:</b> {rep['scope']}", body),
             Paragraph(f"<b>Data source:</b> {rep['data_source']}", warn), Spacer(1, 6)]
    story.append(Paragraph("Summary", h2))
    for s in rep["summary"]:
        story.append(Paragraph(f"• {s}", body))
    for title, rows in rep["tables"]:
        if len(rows) < 2:
            continue
        story.append(Paragraph(title, h2))
        data = [[Paragraph(str(c), small) for c in r] for r in rows]
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story += [t, Spacer(1, 4)]
    for head, key in (("Findings", "findings"), ("Recommended actions", "actions"), ("Assumptions", "assumptions"), ("Limitations", "limitations")):
        if rep[key]:
            story.append(Paragraph(head, h2))
            for s in rep[key]:
                story.append(Paragraph(f"• {s}", body if key != "assumptions" else small))
    story.append(Spacer(1, 10))
    story.append(Paragraph("Generated by Quantum Nexus. Scores are model outputs with explicit assumptions; verify before external use.", small))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(14 * mm, 8 * mm, f"Quantum Nexus — {rep['organisation']} — {rep['title']}")
        canvas.drawRightString(pagesize[0] - 14 * mm, 8 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


__all__ = ["REPORT_TYPES", "build", "to_csv", "to_pdf", "PageBreak"]
