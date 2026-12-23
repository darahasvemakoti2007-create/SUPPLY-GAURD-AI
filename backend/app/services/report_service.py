"""In-memory executive PDF risk report generator for SUPPLYGUARD AI.

Reuses all five existing backend services directly (no duplicated calculations
and no permanent PDF files written to disk).

IMPORTANT:
- Output is 100% synthetic demo intelligence and NOT production-validated.
- Explanations are global permutation importance x z-score deviations, NOT SHAP.
- Simulations are explicitly marked hypothetical.
- Never includes server filesystem paths, environment variables, or secrets.
"""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import networkx as nx
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.core.config import settings
from app.services.geographic_service import get_location_details
from app.services.graph_service import (
    calculate_supplier_criticality,
    get_downstream_impact,
    get_supplier_dependencies,
    load_supply_chain_graph,
)
from app.services.ml_service import (
    get_model_metadata,
    get_supplier_risk_explanation,
    predict_supplier_risk,
)
from app.services.recommendation_service import recommend_alternative_suppliers
from app.services.simulation_service import run_cascading_simulation

# Enterprise restrained palette
NAVY = colors.HexColor("#0f172a")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748b")
ACCENT = colors.HexColor("#0f766e")
AMBER_BG = colors.HexColor("#fef3c7")
AMBER_BORDER = colors.HexColor("#d97706")
AMBER_TEXT = colors.HexColor("#78350f")
LIGHT_BG = colors.HexColor("#f8fafc")
ROW_ALT = colors.HexColor("#f1f5f9")
BORDER = colors.HexColor("#cbd5e1")
RED_TEXT = colors.HexColor("#991b1b")


def _esc(val: Any) -> str:
    if val is None or val == "":
        return "Unavailable"
    return escape(str(val))


def _fmt_num(val: Any, suffix: str = "", decimals: int = 2) -> str:
    if val is None:
        return "Unavailable"
    try:
        return f"{float(val):.{decimals}f}{suffix}"
    except (TypeError, ValueError):
        return _esc(val)


def _fmt_spend_k(val: Any) -> str:
    if val is None:
        return "Unavailable"
    try:
        num = float(val)
        return f"${num / 1000.0:.2f}M" if num >= 1000.0 else f"${num:.1f}k"
    except (TypeError, ValueError):
        return "Unavailable"


def _styled_table(
    rows: list[list[Any]],
    col_widths: list[float] | None = None,
    header_bg: colors.Color = NAVY,
) -> Table:
    tbl = Table(rows, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), header_bg),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 1), (-1, -1), 7.5),
            ("TEXTCOLOR", (0, 1), (-1, -1), SLATE),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ROW_ALT]),
            ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    return tbl


def _safe_filename(supplier_id: str, feature_period: str, include_simulation: bool) -> str:
    clean_id = "".join(ch for ch in supplier_id if ch.isalnum() or ch in ("-", "_")) or "supplier"
    clean_period = "".join(ch for ch in feature_period if ch.isalnum() or ch in ("-", "_")) or "period"
    suffix = "-with-sim" if include_simulation else ""
    return f"SUPPLYGUARD-{clean_id}-{clean_period}{suffix}-report.pdf"


def _add_page_footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(0.65 * inch, 0.52 * inch, letter[0] - 0.65 * inch, 0.52 * inch)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(
        0.65 * inch,
        0.37 * inch,
        "SUPPLYGUARD AI · SYNTHETIC DEMO DATA · NOT PRODUCTION VALIDATED",
    )
    canvas.drawRightString(
        letter[0] - 0.65 * inch,
        0.37 * inch,
        f"Page {doc.page}",
    )
    canvas.restoreState()


def generate_supplier_pdf_report(
    supplier_id: str,
    feature_period: str = "2026-Q4",
    include_simulation: bool = False,
    scenario_type: str = "supplier_shutdown",
    severity: float = 100.0,
    graph: nx.MultiDiGraph | None = None,
    data_dir: Path | str | None = None,
    artifact_dir: Path | str | None = None,
) -> tuple[bytes, str]:
    """Build an in-memory executive PDF risk report for ``supplier_id``.

    Returns ``(pdf_bytes, suggested_filename)``.
    """
    resolved_data_dir = Path(data_dir) if data_dir is not None else settings.data_dir
    resolved_model_dir = Path(artifact_dir) if artifact_dir is not None else settings.model_dir
    G = graph if graph is not None else load_supply_chain_graph(resolved_data_dir)

    # Validate supplier & gather existing service outputs (no duplicated logic)
    deps = get_supplier_dependencies(supplier_id, graph=G, data_dir=resolved_data_dir)
    impact = get_downstream_impact(supplier_id, graph=G, data_dir=resolved_data_dir)
    criticality_list = calculate_supplier_criticality(graph=G, data_dir=resolved_data_dir)
    crit_row = next((r for r in criticality_list if r["supplier_id"] == supplier_id), None)

    prediction = predict_supplier_risk(
        supplier_id=supplier_id,
        feature_period=feature_period,
        data_dir=resolved_data_dir,
        artifact_dir=resolved_model_dir,
    )
    explanation = get_supplier_risk_explanation(
        supplier_id=supplier_id,
        feature_period=feature_period,
        top_k=5,
        data_dir=resolved_data_dir,
        artifact_dir=resolved_model_dir,
    )
    metadata = get_model_metadata(artifact_dir=resolved_model_dir)

    recommendations = recommend_alternative_suppliers(
        supplier_id=supplier_id,
        component_id=None,
        top_k=5,
        data_dir=resolved_data_dir,
    )

    sup_node = dict(G.nodes[supplier_id])
    location_id = sup_node.get("location_id")
    location_detail: dict[str, Any] | None = None
    if location_id:
        try:
            location_detail = get_location_details(str(location_id), data_dir=resolved_data_dir)
        except KeyError:
            location_detail = None

    simulation: dict[str, Any] | None = None
    if include_simulation:
        simulation = run_cascading_simulation(
            supplier_id=supplier_id,
            scenario_type=scenario_type,
            severity=severity,
            feature_period=feature_period,
            graph=G,
            data_dir=resolved_data_dir,
        )

    # Build PDF in memory
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.65 * inch,
        title=f"SUPPLYGUARD AI Executive Risk Report - {supplier_id}",
        author="SUPPLYGUARD AI (Synthetic Demo)",
    )

    base = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "SGTitle",
        parent=base["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        textColor=NAVY,
        alignment=0,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "SGSubtitle",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=10,
        textColor=MUTED,
        spaceAfter=10,
    )
    h2_style = ParagraphStyle(
        "SGH2",
        parent=base["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        textColor=NAVY,
        spaceBefore=12,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "SGBody",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        textColor=SLATE,
        leading=12,
        spaceAfter=5,
    )
    small_style = ParagraphStyle(
        "SGSmall",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        textColor=MUTED,
        leading=10,
        spaceAfter=4,
    )
    banner_style = ParagraphStyle(
        "SGBanner",
        parent=base["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7.8,
        textColor=AMBER_TEXT,
        leading=10.5,
    )

    story: list[Any] = []
    generated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    content_w = letter[0] - 1.3 * inch

    # Cover / Header Block
    story.append(Paragraph("SUPPLYGUARD AI", ParagraphStyle("Eyebrow", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.5, textColor=ACCENT, spaceAfter=3)))
    story.append(Paragraph(f"Executive Supplier Risk Report", title_style))
    story.append(Paragraph(
        f"{_esc(sup_node.get('name'))} ({_esc(supplier_id)}) · Tier {_esc(sup_node.get('tier'))} · Period {_esc(feature_period)}",
        subtitle_style,
    ))
    story.append(HRFlowable(width="100%", thickness=1.5, color=ACCENT, spaceAfter=10))

    # Provenance Warning Banner
    banner_tbl = Table(
        [[Paragraph(
            "SYNTHETIC DEMO DATA NOTICE: All entities, risk scores, ML metrics, recommendations, "
            "and simulations in this report are generated from 100% synthetic datasets. "
            "The ML model is NOT production-validated and does NOT represent real companies or real-world risk.",
            banner_style,
        )]],
        colWidths=[content_w],
    )
    banner_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), AMBER_BG),
        ("BOX", (0, 0), (-1, -1), 0.75, AMBER_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(banner_tbl)
    story.append(Spacer(1, 10))

    # Report Metadata Table
    story.append(_styled_table([
        ["Report Metadata", "Value", "Supplier Profile", "Value"],
        ["Generated (UTC)", generated_utc, "Supplier ID", _esc(supplier_id)],
        ["Observation Period", _esc(feature_period), "Tier / Specialty", f"T{_esc(sup_node.get('tier'))} · {_esc(sup_node.get('specialty_category'))}"],
        ["Forecast Period", _esc(prediction.get("prediction_period")), "Location / Region", f"{_esc(location_id)} · {_esc(sup_node.get('region_code'))}"],
        ["Data Origin", "synthetic (is_synthetic=true)", "Simulation Included", "Yes (hypothetical)" if include_simulation else "No"],
    ], col_widths=[1.35 * inch, 2.25 * inch, 1.35 * inch, 2.25 * inch]))

    # 1. Executive Summary
    story.append(Paragraph("1. Executive Summary", h2_style))
    pre_qual_count = recommendations.get("pre_qualified_count", 0)
    total_alt_count = recommendations.get("total_candidates_found", 0)
    story.append(_styled_table([
        ["Metric", "Value", "Metric", "Value"],
        ["Predicted Risk Prob.", f"{prediction['risk_probability'] * 100:.1f}% ({_esc(prediction['risk_category'])})", "Structural Criticality", _fmt_num(crit_row["criticality_score"] if crit_row else None, "", 3)],
        ["Upstream / Downstream Links", f"{deps['upstream_count']} / {deps['downstream_count']}", "Reachable MFGs / Products", f"{impact['affected_manufacturer_count']} / {impact['affected_product_count']}"],
        ["Total Downstream Nodes", str(impact["total_downstream_nodes"]), "Alternative Suppliers", f"{total_alt_count} found ({pre_qual_count} PRE_QUALIFIED)"],
    ], col_widths=[1.75 * inch, 1.85 * inch, 1.75 * inch, 1.85 * inch]))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        f"For observation quarter {_esc(feature_period)}, the saved synthetic model estimates a "
        f"<b>{prediction['risk_probability'] * 100:.1f}%</b> probability ({_esc(prediction['risk_category'])}) of high-risk status in the next period. "
        f"Structurally, {_esc(supplier_id)} reaches <b>{impact['affected_manufacturer_count']}</b> manufacturing plant(s) and "
        f"<b>{impact['affected_product_count']}</b> final product(s). "
        f"Backup coverage shows <b>{pre_qual_count}</b> PRE_QUALIFIED alternative(s) out of <b>{total_alt_count}</b> total candidate(s).",
        body_style,
    ))

    # 2. ML Prediction & Model Information
    story.append(Paragraph("2. ML Risk Assessment & Model Metadata", h2_style))
    val_m = metadata.get("validation_metrics", {}).get(metadata.get("selected_model", ""), {})
    test_m = metadata.get("test_metrics_selected_model", {})
    story.append(_styled_table([
        ["Model Field", "Value", "Evaluation (Synthetic Only)", "Value"],
        ["Algorithm", _esc(metadata.get("selected_model")), "Validation ROC-AUC / PR-AUC", f"{_fmt_num(val_m.get('roc_auc'), '', 3)} / {_fmt_num(val_m.get('pr_auc'), '', 3)}"],
        ["Model Version", _esc(metadata.get("model_version")), "Validation Recall / Precision", f"{_fmt_num(val_m.get('recall'), '', 3)} / {_fmt_num(val_m.get('precision'), '', 3)}"],
        ["Feature Count", str(metadata.get("feature_count", "Unavailable")), "Untouched Test ROC-AUC", _fmt_num(test_m.get("roc_auc"), "", 3)],
        ["Target Column", _esc(metadata.get("target_column")), "Untouched Test Recall / F1", f"{_fmt_num(test_m.get('recall'), '', 3)} / {_fmt_num(test_m.get('f1_score'), '', 3)}"],
    ], col_widths=[1.45 * inch, 2.15 * inch, 1.85 * inch, 1.75 * inch]))
    story.append(Paragraph(
        "Predicted risk probability is a statistical estimate, not an observed disruption. "
        "Model metrics above are from synthetic temporal splits and are NOT production-validated real-world performance.",
        small_style,
    ))

    # 3. Feature-Level Explanation (NOT SHAP)
    story.append(Paragraph("3. Feature-Level Risk Explanation (Non-Causal)", h2_style))
    story.append(Paragraph(
        "Explanation method: <b>global validation permutation importance × training-split z-score deviation</b>. "
        "These are statistical associations relative to the synthetic training baseline — they are <b>NOT SHAP values</b> and do NOT imply causality.",
        small_style,
    ))
    exp_rows = [["Feature", "Actual", "Train Mean", "Z-Score", "Global Imp.", "Signal"]]
    for item in explanation.get("top_contributing_indicators", []):
        exp_rows.append([
            _esc(item.get("feature")),
            _fmt_num(item.get("actual_value")),
            _fmt_num(item.get("training_mean")),
            f"{item['z_score']:+.3f}" if item.get("z_score") is not None else "Unavailable",
            _fmt_num(item.get("global_importance"), "", 5),
            _esc(item.get("relative_signal")),
        ])
    story.append(_styled_table(exp_rows, col_widths=[2.2 * inch, 0.9 * inch, 0.95 * inch, 0.9 * inch, 1.0 * inch, 1.25 * inch]))

    # 4. Dependencies & Downstream Impact
    story.append(Paragraph("4. Dependency & Downstream Impact Analysis", h2_style))
    out_edges = deps.get("downstream", [])
    if out_edges:
        dep_rows = [["Edge ID", "Downstream", "Component", "Share %", "Lead Time", "Single-Source", "Annual Spend"]]
        for e in out_edges[:10]:
            dep_rows.append([
                _esc(e.get("edge_id")),
                _esc(e.get("target_id")),
                _esc(e.get("component_id")),
                _fmt_num(e.get("volume_share_pct"), "%", 1),
                f"{e['contracted_lead_time_days']}d" if e.get("contracted_lead_time_days") is not None else "Unavailable",
                "Yes" if e.get("is_single_source") else "No",
                _fmt_spend_k(e.get("annual_spend_usd_k")),
            ])
        story.append(_styled_table(dep_rows, col_widths=[0.95 * inch, 0.95 * inch, 0.95 * inch, 0.85 * inch, 0.85 * inch, 1.15 * inch, 1.5 * inch]))
        if len(out_edges) > 10:
            story.append(Paragraph(f"Showing first 10 of {len(out_edges)} outgoing dependency edges.", small_style))
    else:
        story.append(Paragraph("No outgoing dependency edges found for this supplier.", body_style))

    affected_prds = [p["product_id"] for p in impact.get("affected_products", [])]
    affected_mfgs = [m["manufacturer_id"] for m in impact.get("affected_manufacturers", [])]
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        f"<b>Reachable Manufacturers ({len(affected_mfgs)}):</b> {_esc(', '.join(affected_mfgs) if affected_mfgs else 'None')} &nbsp;|&nbsp; "
        f"<b>Reachable Products ({len(affected_prds)}):</b> {_esc(', '.join(affected_prds) if affected_prds else 'None')}",
        body_style,
    ))

    # 5. Geographic Location Context
    story.append(Paragraph("5. Geographic Location Context", h2_style))
    if location_detail:
        coords = (
            f"{location_detail['latitude']:.4f}, {location_detail['longitude']:.4f}"
            if location_detail.get("coordinates_valid")
            and location_detail.get("latitude") is not None
            and location_detail.get("longitude") is not None
            else "Unavailable / invalid"
        )
        story.append(_styled_table([
            ["Hub", "Region / Country", "Corridor", "Coordinates", "Geo Risk", "Nat. Risk", "Composite"],
            [
                _esc(location_detail.get("hub_name")),
                f"{_esc(location_detail.get('region_code'))} ({_esc(location_detail.get('country_code'))})",
                _esc(location_detail.get("trade_corridor_group")),
                coords,
                _fmt_num(location_detail.get("geopolitical_risk_index"), "", 1),
                _fmt_num(location_detail.get("natural_disaster_risk_index"), "", 1),
                f"{_fmt_num(location_detail.get('composite_location_risk_index'), '', 1)} ({_esc(location_detail.get('location_risk_level'))})",
            ],
        ], col_widths=[1.75 * inch, 1.15 * inch, 0.85 * inch, 1.05 * inch, 0.65 * inch, 0.65 * inch, 1.1 * inch]))
    else:
        story.append(Paragraph("Geographic location metadata is unavailable for this supplier.", body_style))

    # 6. Optional Hypothetical Simulation
    if simulation is not None:
        story.append(Paragraph("6. Hypothetical Cascading Failure Simulation (SIMULATED)", h2_style))
        story.append(Paragraph(
            f"<b>HYPOTHETICAL SCENARIO:</b> {_esc(simulation['scenario_type'])} at <b>{simulation['severity']:.0f}%</b> severity "
            f"(ID: {_esc(simulation['simulation_id'])}). This output is deterministic and simulated — NOT a real-world prediction.",
            small_style,
        ))
        cis = simulation["criticality_impact_summary"]
        story.append(_styled_table([
            ["Severity Band", "Total Affected", "SUP / MFG / PRD", "Peak Impact %", "Avg Impact %", "Spend at Risk"],
            [
                _esc(cis.get("overall_severity_band")),
                str(simulation["total_affected_entities"]),
                f"{simulation['entity_impact_counts']['suppliers']} / {simulation['entity_impact_counts']['manufacturers']} / {simulation['entity_impact_counts']['products']}",
                _fmt_num(cis.get("peak_downstream_impact_pct"), "%", 1),
                _fmt_num(cis.get("avg_downstream_impact_pct"), "%", 1),
                _fmt_spend_k(cis.get("direct_annual_spend_at_risk_usd_k")),
            ],
        ], col_widths=[1.15 * inch, 1.0 * inch, 1.25 * inch, 1.1 * inch, 1.1 * inch, 1.6 * inch]))
        if simulation.get("affected_components"):
            story.append(Spacer(1, 4))
            comp_rows = [["Component", "Single-Source", "Raw → Eff. Loss", "Best Alt Status", "Mitigation Credit"]]
            for c in simulation["affected_components"][:8]:
                alt = c["best_alternative"]
                comp_rows.append([
                    f"{_esc(c['component_id'])} ({_esc(c.get('component_name'))})",
                    "Yes" if c["is_single_source"] else "No",
                    f"{c['raw_loss_pct']:.1f}% → {c['effective_loss_pct']:.1f}%",
                    _esc(alt.get("status")),
                    f"{float(alt.get('mitigation_factor', 0)) * 100:.0f}%",
                ])
            story.append(_styled_table(comp_rows, col_widths=[2.5 * inch, 0.9 * inch, 1.3 * inch, 1.35 * inch, 1.15 * inch]))

    # 7. Alternative Supplier Recommendations
    rec_section_num = 7 if simulation is not None else 6
    story.append(Paragraph(f"{rec_section_num}. Alternative Supplier Recommendations", h2_style))
    rec_list = recommendations.get("recommendations", [])
    if rec_list:
        rec_rows = [["Candidate", "Comp.", "Qualification", "Approved?", "Score", "Spare Cap.", "Switch", "Cost Δ"]]
        for r in rec_list:
            attrs = r["attributes"]
            approved_label = "Yes (PRE_QUALIFIED)" if r["is_production_ready"] else "No (NOT approved)"
            rec_rows.append([
                f"{_esc(r['candidate_supplier_id'])} (T{_esc(r.get('candidate_tier'))})",
                _esc(r.get("component_id")),
                _esc(r.get("qualification_status")),
                approved_label,
                f"{r['suitability_score_100']:.1f}/100",
                _fmt_num(attrs.get("spare_capacity_pct"), "%", 1),
                f"{attrs['switching_lead_time_days']}d" if attrs.get("switching_lead_time_days") is not None else "Unavailable",
                f"{attrs['unit_cost_delta_pct']:+.1f}%" if attrs.get("unit_cost_delta_pct") is not None else "Unavailable",
            ])
        story.append(_styled_table(rec_rows, col_widths=[1.05 * inch, 0.7 * inch, 1.05 * inch, 1.25 * inch, 0.75 * inch, 0.75 * inch, 0.65 * inch, 1.0 * inch]))
        story.append(Spacer(1, 3))
        for r in rec_list[:3]:
            tradeoffs = "; ".join(r.get("trade_offs") or []) or "None noted"
            warnings = "; ".join(r.get("missing_data_warnings") or [])
            line = f"<b>{_esc(r['candidate_supplier_id'])} ({_esc(r['component_id'])}):</b> Trade-offs — {_esc(tradeoffs)}"
            if warnings:
                line += f" | Missing data — {_esc(warnings)}"
            story.append(Paragraph(line, small_style))
        story.append(Paragraph(
            "Note: IN_REVIEW and UNQUALIFIED candidates are NOT approved production replacements.",
            ParagraphStyle("QualWarn", parent=small_style, textColor=RED_TEXT, fontName="Helvetica-Bold"),
        ))
    else:
        story.append(Paragraph(
            _esc(recommendations.get("message") or "No compatible alternative suppliers are available in the synthetic dataset."),
            body_style,
        ))

    # 8. Provenance, Limitations & Disclaimer
    disc_num = rec_section_num + 1
    story.append(Paragraph(f"{disc_num}. Synthetic-Data Provenance, Limitations & Disclaimer", h2_style))
    disclaimers = [
        "All records, suppliers, components, relationships, disruptions, and coordinates are 100% synthetic (data_origin='synthetic', is_synthetic=true).",
        "ML predictions come from a saved synthetic-trained classifier and are NOT validated for real-world procurement or financial decisions.",
        "Feature-level explanations use global permutation importance weighted by z-score deviation against the training split — NOT SHAP values and NOT causal claims.",
        "Alternative supplier suitability scores do not constitute verified supplier qualification or approval; IN_REVIEW and UNQUALIFIED candidates require formal onboarding.",
        "Any cascading failure simulation included above is strictly hypothetical and deterministic over a static graph.",
    ]
    for d in disclaimers:
        story.append(Paragraph(f"• {_esc(d)}", small_style))

    doc.build(story, onFirstPage=_add_page_footer, onLaterPages=_add_page_footer)
    pdf_bytes = buf.getvalue()
    buf.close()

    filename = _safe_filename(supplier_id, feature_period, include_simulation)
    return pdf_bytes, filename
