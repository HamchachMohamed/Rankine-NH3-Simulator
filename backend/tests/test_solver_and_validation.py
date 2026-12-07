"""Integration tests for the full flowsheet solver, recycle convergence, conservation, and DWSIM validation."""

import math
import pytest

from flowsheet.presets import (
    get_dwsim_anomaly_replay_preset,
    get_optimized_pure_water_preset,
    get_reference_preset,
)
from solver.flowsheet_solver import solve_flowsheet
from validation.validator import validate_against_reference


def test_reference_preset_converges_and_flags_pinch_anomaly():
    doc = get_reference_preset()
    out = solve_flowsheet(doc, include_diagrams=True)

    assert out.converged is True
    assert out.status == "converged_with_warnings"
    assert out.iterations >= 1
    assert not out.errors

    # Global mass & energy conservation residuals (water enthalpy flow ~458 MW -> < 0.05 kW is < 1e-7 relative)
    assert out.balances["balances_satisfied"] is True
    assert out.balances["global_mass_residual_kg_s"] < 1e-8
    assert out.balances["global_energy_residual_kw"] < 0.05
    assert out.balances["cycle_energy_residual_kw"] < 0.05

    # Check warnings explicitly report HX-3 temperature cross with pure water at PDF flow
    assert any("TEMPERATURE CROSS" in w for w in out.warnings)

    # Performance metrics close to DWSIM (within ~1%)
    assert 31.5 < out.performance["w_turbine_kw"] < 33.0
    assert 0.45 < out.performance["w_pump_kw"] < 0.65
    assert 31.0 < out.performance["w_net_kw"] < 32.5
    assert 2.3 < out.performance["thermal_efficiency_pct"] < 2.7

    # Check diagrams generated from calculated points
    assert len(out.diagrams["cycle_points"]) == 5
    assert len(out.diagrams["nh3_saturation"]["T_C"]) > 20

    # Validation report
    val = validate_against_reference(out.to_dict())
    assert len(val["anomalies"]) >= 2
    dw_rows = [r for r in val["stream_comparisons"] if "DEPTH WATER OUT" in r["stream"] and r["property"] == "Fraction vapeur"]
    assert dw_rows and dw_rows[0]["status"] == "reference_anomaly"


def test_optimized_pure_water_preset_converges_cleanly_without_warnings():
    doc = get_optimized_pure_water_preset()
    out = solve_flowsheet(doc, include_diagrams=False)

    assert out.converged is True
    assert out.status == "converged"
    assert not out.warnings
    assert not out.errors
    assert out.balances["balances_satisfied"] is True
    hx3 = next(e for e in out.equipment.values() if e["name"] == "HX-3")
    assert hx3["metrics"]["temperature_cross"] is False
    assert hx3["metrics"]["pinch_k"] > 1.0


def test_dwsim_anomaly_replay_reproduces_pdf_two_phase_depth_water():
    doc = get_dwsim_anomaly_replay_preset()
    out = solve_flowsheet(doc, include_diagrams=False)
    assert out.converged is True
    streams = {s["name"]: s for s in out.streams.values()}
    assert 0.14 < streams["DEPTH WATER IN"]["vapor_fraction"] < 0.20
    assert 0.16 < streams["DEPTH WATER OUT"]["vapor_fraction"] < 0.22
    assert 6.0 < streams["DEPTH WATER OUT"]["T_c"] < 7.5


def test_parameter_sensitivity_changes_results_physically():
    doc_low = get_optimized_pure_water_preset()
    doc_high = get_optimized_pure_water_preset()
    # Increase pump outlet pressure from ~8.43 atm to 11.0 atm -> higher T_1A, higher W_t, higher W_p
    for n in doc_high.nodes:
        if n.name == "PUMP-1":
            n.params["P_out_pa"] = 11.0 * 101325.0

    out_low = solve_flowsheet(doc_low, include_diagrams=False)
    out_high = solve_flowsheet(doc_high, include_diagrams=False)

    assert out_high.converged is True
    assert out_high.performance["w_turbine_kw"] > out_low.performance["w_turbine_kw"]
    assert out_high.performance["w_pump_kw"] > out_low.performance["w_pump_kw"]
    s1_low = next(s for s in out_low.streams.values() if s["name"] == "1")
    s1_high = next(s for s in out_high.streams.values() if s["name"] == "1")
    assert s1_high["T_c"] > s1_low["T_c"]
    assert math.isclose(s1_high["P_atm"], 11.0, rel_tol=1e-3)


def test_underspecified_stream_fails_validation():
    doc = get_optimized_pure_water_preset()
    for n in doc.nodes:
        if n.name == "SURFACE WATER IN":
            n.params.pop("mass_flow_kg_s", None)
    out = solve_flowsheet(doc, include_diagrams=False)
    assert out.converged is False
    assert out.status == "failed"
    assert any("underspecified" in e for e in out.errors)


def test_isolated_equipment_is_rejected_before_calculation():
    doc = get_optimized_pure_water_preset()
    from flowsheet.schema import FlowsheetNode, Position

    doc.nodes.append(FlowsheetNode(
        id="PUMP_17", name="PUMP-17", type="Pump", position=Position(x=0, y=0), params={}
    ))
    out = solve_flowsheet(doc, include_diagrams=False)
    assert not out.converged
    assert out.iterations == 0
    assert any("PUMP-17" in error and "no incoming connection" in error for error in out.errors)
    assert any("PUMP-17" in error and "no outgoing connection" in error for error in out.errors)


def test_invalid_connection_is_rejected_before_calculation():
    doc = get_optimized_pure_water_preset()
    doc.edges[0].target = "missing-node"
    out = solve_flowsheet(doc, include_diagrams=False)
    assert not out.converged
    assert out.iterations == 0
    assert any("references missing node" in error for error in out.errors)
