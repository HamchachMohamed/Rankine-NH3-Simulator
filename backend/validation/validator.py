"""Validation database from Abstract_2.pdf & COMPLETE_FLOWSHEET.dwxmz and discrepancy analysis."""

from __future__ import annotations

from typing import Any

# Exact reference values extracted from Abstract_2.pdf and COMPLETE_FLOWSHEET.dwxmz
PDF_STREAM_REFERENCE: dict[str, dict[str, Any]] = {
    "1": {
        "T_c": 20.0,
        "P_atm": 8.43441,
        "mass_flow_g_s": 1000.0,
        "vapor_fraction": 1.0,
        "dwsim_enthalpy_kj_kg": -41.3525,
        "source": "Abstract_2.pdf & DWSIM 8.6.6.0",
    },
    "2": {
        "T_c": 9.99996,
        "P_atm": 6.05127,
        "mass_flow_g_s": 1000.0,
        "vapor_fraction": 0.9847,
        "dwsim_enthalpy_kj_kg": -73.5625,
        "source": "Abstract_2.pdf & DWSIM 8.6.6.0",
    },
    "3": {
        "T_c": 9.99996,
        "P_atm": 6.05127,
        "mass_flow_g_s": 1000.0,
        "vapor_fraction": 0.0,
        "dwsim_enthalpy_kj_kg": -1317.3953,
        "source": "Abstract_2.pdf & DWSIM 8.6.6.0",
    },
    "4": {
        "T_c": 10.077,
        "P_atm": 8.43441,
        "mass_flow_g_s": 1000.0,
        "vapor_fraction": 0.0,
        "dwsim_enthalpy_kj_kg": -1316.8786,
        "source": "Abstract_2.pdf & DWSIM 8.6.6.0",
    },
    "1A": {
        "T_c": 20.0,
        "P_atm": 8.43441,
        "mass_flow_g_s": 1000.0,
        "vapor_fraction": 1.0,
        "dwsim_enthalpy_kj_kg": -41.3525,
        "source": "Abstract_2.pdf & DWSIM 8.6.6.0",
    },
    "SURFACE WATER IN": {
        "T_c": 25.0,
        "P_atm": 1.0,
        "mass_flow_g_s": 180771.0,
        "vapor_fraction": 0.0,
        "source": "Abstract_2.pdf & DWSIM 8.6.6.0",
    },
    "SURFACE WATER OUT": {
        "T_c": 23.4342,
        "P_atm": 1.0,
        "mass_flow_g_s": 180771.0,
        "vapor_fraction": 0.0,
        "source": "Abstract_2.pdf & DWSIM 8.6.6.0",
    },
    "DEPTH WATER IN": {
        "T_c": 5.0,
        "P_atm": 1.0,
        "mass_flow_g_s": 35356.4,
        "vapor_fraction": 0.1724,
        "anomaly_note": "DWSIM XML left DEPTH WATER IN at 50 mol% NH3 / 50 mol% H2O (non-physical for water).",
        "source": "Abstract_2.pdf & DWSIM 8.6.6.0",
    },
    "DEPTH WATER OUT": {
        "T_c": 7.04328,
        "P_atm": 1.0,
        "mass_flow_g_s": 35356.4,
        "vapor_fraction": 0.1901,
        "anomaly_note": "Two-phase vapor fraction 0.1901 in PDF stems from 50/50 NH3/H2O mixture in DWSIM XML.",
        "source": "Abstract_2.pdf & DWSIM 8.6.6.0",
    },
}

DWSIM_EQUIPMENT_REFERENCE: dict[str, dict[str, Any]] = {
    "X-1": {"power_kw": 32.2100, "efficiency": 0.75},
    "PUMP-1": {"power_kw": 0.5168, "efficiency": 0.75},
    "HX-2": {"heat_duty_kw": 1275.5260},
    "HX-3": {"heat_duty_kw": 1243.8328},
    "CYCLE": {"w_net_kw": 31.6932, "thermal_efficiency_pct": 2.4847},
}


def validate_against_reference(simulation_result: dict[str, Any]) -> dict[str, Any]:
    """Compare simulated stream & equipment results against Abstract_2.pdf and DWSIM 8.6.6.0."""
    streams_by_name = {
        s["name"]: s for s in simulation_result.get("streams", {}).values()
    }
    equip_by_name = {
        e["name"]: e for e in simulation_result.get("equipment", {}).values()
    }
    perf = simulation_result.get("performance", {})

    stream_comparisons: list[dict[str, Any]] = []
    anomalies: list[dict[str, str]] = [
        {
            "id": "DW_COMPOSITION_ANOMALY",
            "severity": "critical_reference_anomaly",
            "title": "Contamination NH3/H2O dans DEPTH WATER IN (fichier DWSIM & Abstract_2.pdf)",
            "description": (
                "Le fichier original COMPLETE_FLOWSHEET.dwxmz laisse le courant 'DEPTH WATER IN' à une composition "
                "équimolaire de 50 % NH3 / 50 % H2O (48,6 % massique NH3) au lieu de 100 % H2O. C'est pourquoi "
                "Abstract_2.pdf affiche une fraction vapeur de 0,1724 (entrée à 5 °C, 1 atm) et 0,1901 (sortie à 7,04 °C). "
                "Avec de l'eau pure (100 % H2O) au débit PDF de 35 356,4 g/s, l'absorption de ~1237 kW porte la sortie "
                "à ~12,8 °C (> 10 °C), révélant un croisement thermique (pinch négatif) dans HX-3."
            ),
        },
        {
            "id": "PR_EOS_PARAMS_DELTA",
            "severity": "info",
            "title": "Écart mineur des constantes critiques de NH3 (DWSIM vs ThermoPack)",
            "description": (
                "DWSIM utilise Tc=405,4 K, Pc=113,53 bar, ω=0,256 pour NH3, tandis que la base ThermoPack utilise "
                "Tc=405,6 K, Pc=114,70 bar, ω=0,250. Cela explique un écart ~2 % sur Psat(NH3) et < 0,6 % sur les "
                "puissances et bilans thermiques."
            ),
        },
    ]

    for sname, ref in PDF_STREAM_REFERENCE.items():
        sim = streams_by_name.get(sname)
        if sim is None:
            continue
        for prop_key, label, unit, tol_rel, tol_abs in [
            ("T_c", "Température", "°C", 0.08, 1.0),
            ("P_atm", "Pression", "atm", 0.03, 0.25),
            ("mass_flow_g_s", "Débit massique", "g/s", 0.02, 1.0),
            ("vapor_fraction", "Fraction vapeur", "frac", 0.05, 0.02),
        ]:
            ref_val = ref.get(prop_key)
            sim_val = sim.get(prop_key)
            if ref_val is None or sim_val is None:
                continue
            abs_err = sim_val - ref_val
            rel_err_pct = (abs(abs_err) / abs(ref_val) * 100.0) if abs(ref_val) > 1e-9 else None

            if "DEPTH WATER" in sname and prop_key in ("T_c", "vapor_fraction") and sim["composition_mol"]["NH3"] < 0.01:
                status = "reference_anomaly"
            elif abs(abs_err) <= tol_abs or (rel_err_pct is not None and rel_err_pct <= tol_rel * 100.0):
                status = "validated"
            else:
                status = "deviation"

            stream_comparisons.append(
                {
                    "stream": sname,
                    "property": label,
                    "unit": unit,
                    "reference": ref_val,
                    "calculated": sim_val,
                    "abs_error": abs_err,
                    "rel_error_pct": rel_err_pct,
                    "status": status,
                    "note": ref.get("anomaly_note", ""),
                }
            )

    equipment_comparisons: list[dict[str, Any]] = []
    # X-1
    if "X-1" in equip_by_name:
        sim_w = equip_by_name["X-1"]["metrics"].get("power_kw")
        ref_w = DWSIM_EQUIPMENT_REFERENCE["X-1"]["power_kw"]
        if sim_w is not None:
            equipment_comparisons.append(
                _build_comp_row("X-1", "Puissance turbine", "kW", ref_w, sim_w, tol_pct=5.0)
            )
    # PUMP-1
    if "PUMP-1" in equip_by_name:
        sim_w = equip_by_name["PUMP-1"]["metrics"].get("power_kw")
        ref_w = DWSIM_EQUIPMENT_REFERENCE["PUMP-1"]["power_kw"]
        if sim_w is not None:
            equipment_comparisons.append(
                _build_comp_row("PUMP-1", "Puissance pompe", "kW", ref_w, sim_w, tol_pct=10.0)
            )
    # HX-2
    if "HX-2" in equip_by_name:
        sim_q = equip_by_name["HX-2"]["metrics"].get("heat_duty_kw")
        ref_q = DWSIM_EQUIPMENT_REFERENCE["HX-2"]["heat_duty_kw"]
        if sim_q is not None:
            equipment_comparisons.append(
                _build_comp_row("HX-2", "Puissance thermique HX-2", "kW", ref_q, sim_q, tol_pct=5.0)
            )
    # HX-3
    if "HX-3" in equip_by_name:
        sim_q = equip_by_name["HX-3"]["metrics"].get("heat_duty_kw")
        ref_q = DWSIM_EQUIPMENT_REFERENCE["HX-3"]["heat_duty_kw"]
        if sim_q is not None:
            equipment_comparisons.append(
                _build_comp_row("HX-3", "Puissance thermique HX-3", "kW", ref_q, sim_q, tol_pct=5.0)
            )
    # Cycle summary
    if perf.get("w_net_kw") is not None:
        equipment_comparisons.append(
            _build_comp_row("Cycle", "Puissance nette Wnet", "kW", DWSIM_EQUIPMENT_REFERENCE["CYCLE"]["w_net_kw"], perf["w_net_kw"], tol_pct=5.0)
        )
    if perf.get("thermal_efficiency_pct") is not None:
        equipment_comparisons.append(
            _build_comp_row(
                "Cycle",
                "Rendement thermique η",
                "%",
                DWSIM_EQUIPMENT_REFERENCE["CYCLE"]["thermal_efficiency_pct"],
                perf["thermal_efficiency_pct"],
                tol_pct=5.0,
            )
        )

    return {
        "stream_comparisons": stream_comparisons,
        "equipment_comparisons": equipment_comparisons,
        "anomalies": anomalies,
    }


def _build_comp_row(
    target: str,
    prop: str,
    unit: str,
    ref_val: float,
    sim_val: float,
    tol_pct: float = 5.0,
) -> dict[str, Any]:
    abs_err = sim_val - ref_val
    rel_err_pct = (abs(abs_err) / abs(ref_val) * 100.0) if abs(ref_val) > 1e-9 else 0.0
    return {
        "stream": target,
        "property": prop,
        "unit": unit,
        "reference": ref_val,
        "calculated": sim_val,
        "abs_error": abs_err,
        "rel_error_pct": rel_err_pct,
        "status": "validated" if rel_err_pct <= tol_pct else "deviation",
    }
