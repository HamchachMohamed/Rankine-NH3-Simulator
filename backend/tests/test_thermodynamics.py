"""Independent validation tests for the ThermoPack Peng-Robinson engine and Pint units."""

import math
import pytest

from thermodynamics.engine import ThermoPackPREngine, get_default_thermo_engine
from thermodynamics.units import (
    convert,
    from_si_mass_flow,
    from_si_pressure,
    from_si_temperature,
    to_si_mass_flow,
    to_si_pressure,
    to_si_temperature,
)


@pytest.fixture(scope="module")
def thermo() -> ThermoPackPREngine:
    return get_default_thermo_engine()


def test_pint_unit_conversions():
    assert math.isclose(to_si_temperature(20.0, "°C"), 293.15, rel_tol=1e-9)
    assert math.isclose(from_si_temperature(283.15, "°C"), 10.0, rel_tol=1e-9)
    assert math.isclose(to_si_pressure(1.0, "atm"), 101325.0, rel_tol=1e-9)
    assert math.isclose(to_si_pressure(1.0, "bar"), 100000.0, rel_tol=1e-9)
    assert math.isclose(to_si_pressure(100.0, "kPa"), 100000.0, rel_tol=1e-9)
    assert math.isclose(from_si_pressure(854616.59325, "atm"), 8.43441, rel_tol=1e-5)
    assert math.isclose(to_si_mass_flow(1000.0, "g/s"), 1.0, rel_tol=1e-9)
    assert math.isclose(from_si_mass_flow(1.0, "g/s"), 1000.0, rel_tol=1e-9)
    assert math.isclose(convert(-41.35, "kJ/kg", "J/kg"), -41350.0, rel_tol=1e-9)


def test_nh3_saturation_properties(thermo: ThermoPackPREngine):
    z_nh3 = (1.0, 0.0)
    st_20 = thermo.flash_tv(293.15, 1.0, z_nh3)
    assert st_20.phase == "Vapor"
    assert math.isclose(st_20.vapor_fraction, 1.0, abs_tol=1e-9)
    # Peng-Robinson NH3 Psat at 20 C is ~8.43-8.60 atm
    assert 8.2 < st_20.P_pa / 101325.0 < 8.8
    assert 0.85 < st_20.z_factor < 0.96
    assert st_20.rho_kg_m3 > 5.0

    st_10_l = thermo.flash_tv(283.15, 0.0, z_nh3)
    assert st_10_l.phase == "Liquid"
    assert math.isclose(st_10_l.vapor_fraction, 0.0, abs_tol=1e-9)
    assert 5.8 < st_10_l.P_pa / 101325.0 < 6.4
    assert st_10_l.rho_kg_m3 > 550.0
    assert st_20.h_j_kg > st_10_l.h_j_kg


def test_water_subcooled_liquid(thermo: ThermoPackPREngine):
    z_h2o = (0.0, 1.0)
    st_sw = thermo.flash_tp(298.15, 101325.0, z_h2o)
    assert st_sw.phase == "Liquid"
    assert math.isclose(st_sw.vapor_fraction, 0.0, abs_tol=1e-9)
    # With Peneloux VT, density at 25 C should be ~996 kg/m3
    assert 985.0 < st_sw.rho_kg_m3 < 1005.0
    assert st_sw.cp_j_kg_k is not None and st_sw.cp_j_kg_k > 3500.0

    st_dw = thermo.flash_tp(278.15, 101325.0, z_h2o)
    assert st_dw.phase == "Liquid"
    assert math.isclose(st_dw.vapor_fraction, 0.0, abs_tol=1e-9)


def test_flash_roundtrip_consistency(thermo: ThermoPackPREngine):
    z_nh3 = (1.0, 0.0)
    st_orig = thermo.flash_tv(293.15, 1.0, z_nh3)
    st_ph = thermo.flash_ph(st_orig.P_pa, st_orig.h_j_kg, z_nh3)
    st_ps = thermo.flash_ps(st_orig.P_pa, st_orig.s_j_kg_k, z_nh3)
    st_pv = thermo.flash_pv(st_orig.P_pa, 1.0, z_nh3)
    assert math.isclose(st_ph.T_k, st_orig.T_k, abs_tol=1e-3)
    assert math.isclose(st_ps.T_k, st_orig.T_k, abs_tol=1e-3)
    assert math.isclose(st_pv.T_k, st_orig.T_k, abs_tol=1e-3)


def test_binary_mixture_two_phase_flash(thermo: ThermoPackPREngine):
    # Reproduces the DWSIM 50/50 NH3/H2O mixture behavior at 5 C, 1 atm
    st_mix = thermo.flash_tp(278.15, 101325.0, (0.5, 0.5))
    assert st_mix.phase == "Two-Phase"
    assert 0.10 < st_mix.vapor_fraction < 0.25


def test_saturation_curve_generation(thermo: ThermoPackPREngine):
    curve = thermo.saturation_curve("NH3", t_min_k=260.0, t_max_k=350.0, n_points=20)
    assert len(curve["T_C"]) == 20
    assert curve["P_atm"][-1] > curve["P_atm"][0]
    assert all(hv > hl for hv, hl in zip(curve["h_vap_kJ_kg"], curve["h_liq_kJ_kg"]))
