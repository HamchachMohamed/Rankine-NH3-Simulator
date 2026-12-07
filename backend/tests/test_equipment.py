"""Independent unit tests for Turbine, Pump, HeatExchanger, and RecycleBlock."""

import math
import pytest

from equipment.heat_exchanger import HeatExchanger
from equipment.pump import Pump
from equipment.recycle import RecycleBlock
from equipment.turbine import Turbine
from streams.models import EnergyStream, MaterialStream
from thermodynamics.engine import get_default_thermo_engine


@pytest.fixture(scope="module")
def thermo():
    return get_default_thermo_engine()


def test_turbine_isentropic_and_real_expansion(thermo):
    s1 = MaterialStream("1", "1", spec_type="TV", composition_mol=(1.0, 0.0), mass_flow_kg_s=1.0, T_k=293.15, vapor_fraction=1.0)
    s1.flash(thermo)
    s2 = MaterialStream("2", "2", spec_type="CALCULATED")
    e1 = EnergyStream("E1", "E1")

    p_out = thermo.flash_tv(283.15, 0.0, (1.0, 0.0)).P_pa
    turb = Turbine("X-1", "X-1", "1", "2", "E1", calc_mode="OutletPressure", P_out_pa=p_out, isentropic_efficiency=0.75)
    res = turb.solve(thermo, {"1": s1, "2": s2}, {"E1": e1})

    assert res.converged is True
    assert not res.errors
    # Compare power and outlet vapor fraction against DWSIM PR (~32.16 kW, VF ~0.9846)
    assert 31.5 < res.metrics["power_kw"] < 33.0
    assert math.isclose(res.metrics["power_kw"], e1.power_kw, rel_tol=1e-9)
    assert 0.980 < s2.vapor_fraction < 0.990
    assert res.mass_balance_residual_kg_s < 1e-12
    assert res.energy_balance_residual_kw < 1e-9

    # Check eta_t definition directly
    eta_calc = (res.metrics["h_in_kj_kg"] - res.metrics["h_out_real_kj_kg"]) / (
        res.metrics["h_in_kj_kg"] - res.metrics["h_out_isentropic_kj_kg"]
    )
    assert math.isclose(eta_calc, 0.75, abs_tol=1e-5)


def test_turbine_rejects_compression(thermo):
    s1 = MaterialStream("1", "1", spec_type="TV", composition_mol=(1.0, 0.0), mass_flow_kg_s=1.0, T_k=283.15, vapor_fraction=1.0)
    s1.flash(thermo)
    s2 = MaterialStream("2", "2", spec_type="CALCULATED")
    turb = Turbine("X-1", "X-1", "1", "2", P_out_pa=s1.P_pa * 1.5, isentropic_efficiency=0.75)
    res = turb.solve(thermo, {"1": s1, "2": s2}, {})
    assert res.converged is False
    assert len(res.errors) >= 1


def test_pump_liquid_compression(thermo):
    s3 = MaterialStream("3", "3", spec_type="TV", composition_mol=(1.0, 0.0), mass_flow_kg_s=1.0, T_k=283.15, vapor_fraction=0.0)
    s3.flash(thermo)
    s4 = MaterialStream("4", "4", spec_type="CALCULATED")
    e4 = EnergyStream("E4", "E4")

    p_high = thermo.flash_tv(293.15, 1.0, (1.0, 0.0)).P_pa
    pump = Pump("PUMP-1", "PUMP-1", "3", "4", "E4", calc_mode="OutletPressure", P_out_pa=p_high, isentropic_efficiency=0.75)
    res = pump.solve(thermo, {"3": s3, "4": s4}, {"E4": e4})

    assert res.converged is True
    assert not res.errors
    assert 0.45 < res.metrics["power_kw"] < 0.65
    assert math.isclose(res.metrics["power_kw"], e4.power_kw, rel_tol=1e-9)
    assert s4.vapor_fraction == 0.0
    assert s4.T_k > s3.T_k
    assert res.mass_balance_residual_kg_s < 1e-12
    assert res.energy_balance_residual_kw < 1e-9


def test_heat_exchanger_evaporator_and_pinch(thermo):
    # Cold side: NH3 liquid at 10.09 C, Psat(20C) -> heated to VF=1.0
    p_high = thermo.flash_tv(293.15, 1.0, (1.0, 0.0)).P_pa
    s4 = MaterialStream("4", "4", spec_type="TP", composition_mol=(1.0, 0.0), mass_flow_kg_s=1.0, T_k=283.24, P_pa=p_high)
    s4.flash(thermo)
    s1a = MaterialStream("1A", "1A", spec_type="CALCULATED")

    sw_in = MaterialStream("SW_IN", "SURFACE WATER IN", spec_type="TP", composition_mol=(0.0, 1.0), mass_flow_kg_s=180.7714591, T_k=298.15, P_pa=101325.0)
    sw_in.flash(thermo)
    sw_out = MaterialStream("SW_OUT", "SURFACE WATER OUT", spec_type="CALCULATED")

    hx2 = HeatExchanger(
        "HX-2",
        "HX-2",
        inlet1_id="4",
        outlet1_id="1A",
        inlet2_id="SW_IN",
        outlet2_id="SW_OUT",
        calc_mode="OutletVaporFraction1",
        target_vapor_fraction1=1.0,
        flow_direction="CounterCurrent",
    )
    res = hx2.solve(thermo, {"4": s4, "1A": s1a, "SW_IN": sw_in, "SW_OUT": sw_out}, {})

    assert res.converged is True
    assert not res.errors
    assert not res.metrics["temperature_cross"]
    assert res.metrics["pinch_k"] > 3.0
    assert 23.0 < (sw_out.T_k - 273.15) < 24.0
    assert 1250.0 < res.metrics["heat_duty_kw"] < 1290.0
    assert res.energy_balance_residual_kw < 1e-6
    assert res.mass_balance_residual_kg_s < 1e-12


def test_heat_exchanger_detects_temperature_cross_with_pure_water(thermo):
    # Pure water at 35.3564 kg/s, 5 C cannot absorb 1237 kW below 10 C -> must flag temperature cross!
    s2 = MaterialStream("2", "2", spec_type="TV", composition_mol=(1.0, 0.0), mass_flow_kg_s=1.0, T_k=283.15, vapor_fraction=0.985)
    s2.flash(thermo)
    s3 = MaterialStream("3", "3", spec_type="CALCULATED")

    dw_in = MaterialStream("DW_IN", "DEPTH WATER IN", spec_type="TP", composition_mol=(0.0, 1.0), mass_flow_kg_s=35.35637892, T_k=278.15, P_pa=101325.0)
    dw_in.flash(thermo)
    dw_out = MaterialStream("DW_OUT", "DEPTH WATER OUT", spec_type="CALCULATED")

    hx3 = HeatExchanger(
        "HX-3",
        "HX-3",
        inlet1_id="2",
        outlet1_id="3",
        inlet2_id="DW_IN",
        outlet2_id="DW_OUT",
        calc_mode="OutletVaporFraction1",
        target_vapor_fraction1=0.0,
        flow_direction="CounterCurrent",
    )
    res = hx3.solve(thermo, {"2": s2, "3": s3, "DW_IN": dw_in, "DW_OUT": dw_out}, {})
    assert res.converged is True
    assert res.metrics["temperature_cross"] is True
    assert res.metrics["pinch_k"] < 0.0
    assert any("TEMPERATURE CROSS" in w for w in res.warnings)


def test_heat_exchanger_design_ua_mode(thermo):
    # Verify Design_UA solver matches Q = U*A*F*LMTD
    s_hot_in = MaterialStream("H_IN", "H_IN", spec_type="TP", composition_mol=(0.0, 1.0), mass_flow_kg_s=10.0, T_k=303.15, P_pa=101325.0)
    s_hot_in.flash(thermo)
    s_hot_out = MaterialStream("H_OUT", "H_OUT", spec_type="CALCULATED")
    s_cold_in = MaterialStream("C_IN", "C_IN", spec_type="TP", composition_mol=(0.0, 1.0), mass_flow_kg_s=10.0, T_k=283.15, P_pa=101325.0)
    s_cold_in.flash(thermo)
    s_cold_out = MaterialStream("C_OUT", "C_OUT", spec_type="CALCULATED")

    hx = HeatExchanger(
        "HX-UA",
        "HX-UA",
        "H_IN",
        "H_OUT",
        "C_IN",
        "C_OUT",
        calc_mode="Design_UA",
        U_w_m2k=2000.0,
        area_m2=25.0,
        flow_direction="CounterCurrent",
    )
    res = hx.solve(thermo, {"H_IN": s_hot_in, "H_OUT": s_hot_out, "C_IN": s_cold_in, "C_OUT": s_cold_out}, {})
    assert res.converged is True
    q_calc = res.metrics["heat_duty_kw"]
    ua_lmtd = 2000.0 * 25.0 * res.metrics["lmtd_k"] / 1000.0
    assert math.isclose(q_calc, ua_lmtd, rel_tol=1e-4)


def test_recycle_block_convergence(thermo):
    s_in = MaterialStream("1A", "1A", spec_type="TV", composition_mol=(1.0, 0.0), mass_flow_kg_s=1.0, T_k=293.15, vapor_fraction=1.0)
    s_in.flash(thermo)
    s_out = MaterialStream("1", "1", spec_type="TV", composition_mol=(1.0, 0.0), mass_flow_kg_s=1.0, T_k=290.0, vapor_fraction=0.95)
    s_out.flash(thermo)

    rec = RecycleBlock("R-1", "R-1", "1A", "1", method="Relaxation", relaxation_factor=0.7, max_iterations=50)
    converged = False
    for it in range(1, 51):
        conv, div, _ = rec.evaluate_and_update(thermo, {"1A": s_in, "1": s_out}, it)
        assert not div
        if conv:
            converged = True
            break
    assert converged is True
    assert math.isclose(s_out.T_k, s_in.T_k, abs_tol=0.05)
