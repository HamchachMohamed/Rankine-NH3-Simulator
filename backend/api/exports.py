"""Export generators for CSV, Excel (.xlsx), and technical PDF simulation reports."""

from __future__ import annotations

import csv
import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_csv_bytes(simulation_result: dict[str, Any]) -> bytes:
    """Export stream table, equipment summary, and cycle performance to UTF-8 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(["=== STREAMS ==="])
    writer.writerow(
        [
            "Stream",
            "Status",
            "Phase",
            "T (°C)",
            "P (atm)",
            "P (Pa)",
            "Mass Flow (kg/s)",
            "Molar Flow (mol/s)",
            "Vol Flow (m3/s)",
            "Enthalpy (kJ/kg)",
            "Entropy (kJ/kg.K)",
            "Density (kg/m3)",
            "Z Factor",
            "Vapor Fraction",
            "x_NH3",
            "x_H2O",
        ]
    )
    for s in simulation_result.get("streams", {}).values():
        comp = s.get("composition_mol") or {}
        writer.writerow(
            [
                s.get("name"),
                s.get("status"),
                s.get("phase"),
                _fmt(s.get("T_c"), 4),
                _fmt(s.get("P_atm"), 5),
                _fmt(s.get("P_pa"), 2),
                _fmt(s.get("mass_flow_kg_s"), 5),
                _fmt(s.get("molar_flow_mol_s"), 4),
                _fmt(s.get("volumetric_flow_m3_s"), 6),
                _fmt(s.get("enthalpy_kj_kg"), 4),
                _fmt(s.get("entropy_kj_kg_k"), 5),
                _fmt(s.get("density_kg_m3"), 4),
                _fmt(s.get("z_factor"), 5),
                _fmt(s.get("vapor_fraction"), 5),
                _fmt(comp.get("NH3"), 4),
                _fmt(comp.get("H2O"), 4),
            ]
        )

    writer.writerow([])
    writer.writerow(["=== EQUIPMENT ==="])
    writer.writerow(["Name", "Type", "Converged", "Power / Heat Duty (kW)", "Efficiency", "Pinch (K)"])
    for eq in simulation_result.get("equipment", {}).values():
        m = eq.get("metrics", {})
        duty = m.get("power_kw", m.get("heat_duty_kw"))
        eff = m.get("isentropic_efficiency")
        pinch = m.get("pinch_k")
        writer.writerow(
            [
                eq.get("name"),
                eq.get("type"),
                eq.get("converged"),
                _fmt(duty, 4),
                _fmt(eff, 4),
                _fmt(pinch, 4),
            ]
        )

    writer.writerow([])
    writer.writerow(["=== PERFORMANCE & BALANCES ==="])
    perf = simulation_result.get("performance", {})
    bal = simulation_result.get("balances", {})
    for k, v in {**perf, **bal}.items():
        writer.writerow([k, v])

    return buf.getvalue().encode("utf-8-sig")


def generate_excel_bytes(simulation_result: dict[str, Any], validation_result: dict[str, Any] | None = None) -> bytes:
    """Export formatted multi-sheet Excel workbook (.xlsx)."""
    wb = Workbook()
    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    # Sheet 1: Streams
    ws_s = wb.active
    ws_s.title = "Streams"
    s_headers = [
        "Stream",
        "Status",
        "Phase",
        "T (°C)",
        "P (atm)",
        "Mass Flow (kg/s)",
        "Molar Flow (mol/s)",
        "Vol Flow (m3/s)",
        "Enthalpy (kJ/kg)",
        "Entropy (kJ/kg.K)",
        "Density (kg/m3)",
        "Z Factor",
        "Vapor Fraction",
        "x_NH3 (mol)",
        "x_H2O (mol)",
    ]
    ws_s.append(s_headers)
    _style_header(ws_s, header_fill, header_font)
    for s in simulation_result.get("streams", {}).values():
        comp = s.get("composition_mol") or {}
        ws_s.append(
            [
                s.get("name"),
                s.get("status"),
                s.get("phase"),
                s.get("T_c"),
                s.get("P_atm"),
                s.get("mass_flow_kg_s"),
                s.get("molar_flow_mol_s"),
                s.get("volumetric_flow_m3_s"),
                s.get("enthalpy_kj_kg"),
                s.get("entropy_kj_kg_k"),
                s.get("density_kg_m3"),
                s.get("z_factor"),
                s.get("vapor_fraction"),
                comp.get("NH3"),
                comp.get("H2O"),
            ]
        )

    # Sheet 2: Equipment & Performance
    ws_e = wb.create_sheet("Equipment_Performance")
    ws_e.append(["Unit", "Type", "Converged", "Duty / Power (kW)", "Efficiency", "LMTD (K)", "Pinch (K)", "Mass Res (kg/s)", "Energy Res (kW)"])
    _style_header(ws_e, header_fill, header_font)
    for eq in simulation_result.get("equipment", {}).values():
        m = eq.get("metrics", {})
        ws_e.append(
            [
                eq.get("name"),
                eq.get("type"),
                eq.get("converged"),
                m.get("power_kw", m.get("heat_duty_kw")),
                m.get("isentropic_efficiency"),
                m.get("lmtd_k"),
                m.get("pinch_k"),
                eq.get("mass_balance_residual_kg_s"),
                eq.get("energy_balance_residual_kw"),
            ]
        )
    ws_e.append([])
    ws_e.append(["Global Metric", "Value"])
    for k, v in simulation_result.get("performance", {}).items():
        ws_e.append([k, v])
    for k, v in simulation_result.get("balances", {}).items():
        ws_e.append([k, v])

    # Sheet 3: Validation
    if validation_result:
        ws_v = wb.create_sheet("DWSIM_Validation")
        ws_v.append(["Target", "Property", "Unit", "Reference (PDF/DWSIM)", "Calculated", "Abs Error", "Rel Error (%)", "Status"])
        _style_header(ws_v, header_fill, header_font)
        for row in validation_result.get("stream_comparisons", []) + validation_result.get("equipment_comparisons", []):
            ws_v.append(
                [
                    row.get("stream"),
                    row.get("property"),
                    row.get("unit"),
                    row.get("reference"),
                    row.get("calculated"),
                    row.get("abs_error"),
                    row.get("rel_error_pct"),
                    row.get("status"),
                ]
            )

    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = max((len(str(cell.value or "")) for cell in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 32)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def generate_pdf_bytes(
    project_name: str,
    simulation_result: dict[str, Any],
    validation_result: dict[str, Any] | None = None,
) -> bytes:
    """Generate a technical PDF simulation & validation report."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=28, leftMargin=28, topMargin=32, bottomMargin=32)
    styles = getSampleStyleSheet()
    story: list[Any] = []

    story.append(Paragraph(f"Rapport Technique de Simulation — {project_name}", styles["Title"]))
    story.append(
        Paragraph(
            f"Statut : <b>{simulation_result.get('status', 'N/A')}</b> | "
            f"Itérations recyclage : {simulation_result.get('iterations', 0)} | "
            f"Modèle : {simulation_result.get('performance', {}).get('thermo_model', 'Peng-Robinson')}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))

    # Performance summary
    perf = simulation_result.get("performance", {})
    bal = simulation_result.get("balances", {})
    story.append(Paragraph("1. Performance Globale & Conservation", styles["Heading2"]))
    perf_rows = [
        ["Indicateur", "Valeur", "Unité"],
        ["Puissance Turbine (Wt)", _fmt(perf.get("w_turbine_kw"), 4), "kW"],
        ["Puissance Pompe (Wp)", _fmt(perf.get("w_pump_kw"), 4), "kW"],
        ["Puissance Nette (Wnet)", _fmt(perf.get("w_net_kw"), 4), "kW"],
        ["Chaleur Absorbée (HX-2)", _fmt(perf.get("q_absorbed_kw"), 3), "kW"],
        ["Chaleur Rejetée (HX-3)", _fmt(perf.get("q_rejected_kw"), 3), "kW"],
        ["Rendement du Cycle (η)", _fmt(perf.get("thermal_efficiency_pct"), 4), "%"],
        ["Résidu Bilan Matière Global", f"{bal.get('global_mass_residual_kg_s', 0):.3e}", "kg/s"],
        ["Résidu Bilan Énergie Global", f"{bal.get('global_energy_residual_kw', 0):.3e}", "kW"],
    ]
    story.append(_styled_table(perf_rows))
    story.append(Spacer(1, 12))

    # Streams table
    story.append(Paragraph("2. Tableau des Courants Matériels", styles["Heading2"]))
    s_rows = [["Courant", "Phase", "T (°C)", "P (atm)", "Débit (kg/s)", "h (kJ/kg)", "s (kJ/kg.K)", "Frac. Vap."]]
    for s in simulation_result.get("streams", {}).values():
        s_rows.append(
            [
                str(s.get("name", "")),
                str(s.get("phase", "")),
                _fmt(s.get("T_c"), 3),
                _fmt(s.get("P_atm"), 4),
                _fmt(s.get("mass_flow_kg_s"), 3),
                _fmt(s.get("enthalpy_kj_kg"), 2),
                _fmt(s.get("entropy_kj_kg_k"), 4),
                _fmt(s.get("vapor_fraction"), 4),
            ]
        )
    story.append(_styled_table(s_rows))
    story.append(Spacer(1, 12))

    # Warnings & Anomalies
    warnings = simulation_result.get("warnings", [])
    if warnings:
        story.append(Paragraph("3. Avertissements Thermodynamiques", styles["Heading2"]))
        for w in warnings:
            story.append(Paragraph(f"• {w}", styles["Normal"]))
        story.append(Spacer(1, 10))

    if validation_result and validation_result.get("anomalies"):
        story.append(Paragraph("4. Anomalies Scientifiques & Écarts DWSIM/PDF", styles["Heading2"]))
        for anom in validation_result["anomalies"]:
            story.append(Paragraph(f"<b>{anom['title']}</b>: {anom['description']}", styles["Normal"]))
            story.append(Spacer(1, 4))

    doc.build(story)
    return buf.getvalue()


def _fmt(val: Any, decimals: int = 4) -> str:
    if val is None:
        return "—"
    if isinstance(val, (int, float)):
        return f"{val:.{decimals}f}"
    return str(val)


def _style_header(ws: Any, fill: PatternFill, font: Font) -> None:
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font


def _styled_table(data: list[list[str]]) -> Table:
    t = Table(data, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
            ]
        )
    )
    return t
