"""Thermodynamic engine abstraction and ThermoPack Peng-Robinson implementation."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Literal, Protocol

import numpy as np
from scipy.optimize import brentq
from thermopack.cubic import cubic

# ThermoPack wraps a stateful Fortran library; serialize calls with a re-entrant lock.
_THERMO_LOCK = threading.RLock()

R_GAS = 8.31446261815324  # J / (mol * K)

COMPONENTS = ("NH3", "H2O")
COMPONENT_NAMES = {
    "NH3": "Ammonia",
    "H2O": "Water",
}


@dataclass(frozen=True)
class ThermoState:
    """Complete thermodynamic state of a material stream at equilibrium."""

    T_k: float
    P_pa: float
    z_mol: tuple[float, float]
    w_mass: tuple[float, float]
    molar_weight_g_mol: float
    vapor_fraction: float
    liquid_fraction: float
    phase: Literal["Liquid", "Vapor", "Two-Phase"]
    h_j_kg: float
    s_j_kg_k: float
    h_j_mol: float
    s_j_mol_k: float
    rho_kg_m3: float
    v_m3_mol: float
    z_factor: float
    cp_j_kg_k: float | None = None
    x_liq: tuple[float, float] = (0.0, 0.0)
    y_vap: tuple[float, float] = (0.0, 0.0)
    notes: list[str] = field(default_factory=list)


class ThermoEngine(Protocol):
    """Protocol for thermodynamic engines so backends can be swapped or extended."""

    @property
    def model_name(self) -> str: ...

    def molar_weight(self, z_mol: tuple[float, float]) -> float: ...

    def flash_tp(self, T_k: float, P_pa: float, z_mol: tuple[float, float]) -> ThermoState: ...

    def flash_ph(self, P_pa: float, h_j_kg: float, z_mol: tuple[float, float]) -> ThermoState: ...

    def flash_ps(self, P_pa: float, s_j_kg_k: float, z_mol: tuple[float, float]) -> ThermoState: ...

    def flash_tv(self, T_k: float, vapor_fraction: float, z_mol: tuple[float, float]) -> ThermoState: ...

    def flash_pv(self, P_pa: float, vapor_fraction: float, z_mol: tuple[float, float]) -> ThermoState: ...

    def saturation_curve(
        self, component: Literal["NH3", "H2O"], t_min_k: float, t_max_k: float, n_points: int = 80
    ) -> dict[str, list[float]]: ...


def _normalize_z(z_mol: tuple[float, float] | list[float]) -> tuple[float, float]:
    z0, z1 = float(z_mol[0]), float(z_mol[1])
    if z0 < -1e-12 or z1 < -1e-12:
        raise ValueError(f"Negative mole fraction in composition: {z_mol}")
    z0 = max(0.0, z0)
    z1 = max(0.0, z1)
    total = z0 + z1
    if total <= 0.0:
        raise ValueError("Total mole fraction must be positive.")
    return (z0 / total, z1 / total)


class ThermoPackPREngine:
    """Peng-Robinson thermodynamic engine backed by ThermoPack (NH3, H2O)."""

    def __init__(
        self,
        kij_nh3_h2o: float = -0.2533,
        use_volume_translation: bool = True,
    ) -> None:
        with _THERMO_LOCK:
            self._pr = cubic("NH3,H2O", "PR")
            self._pr.set_kij(1, 2, kij_nh3_h2o)
            if use_volume_translation:
                self._pr.init_peneloux_volume_translation()
            self._mw = (
                float(self._pr.compmoleweight(1)),  # g/mol
                float(self._pr.compmoleweight(2)),  # g/mol
            )
            self._tc = (
                float(self._pr.critical_temperature(1)),
                float(self._pr.critical_temperature(2)),
            )
            self._pc = (
                float(self._pr.critical_pressure(1)),
                float(self._pr.critical_pressure(2)),
            )
            self._kij = kij_nh3_h2o
            self._use_vt = use_volume_translation
            self._sat_cache: dict[tuple[str, float, float, int], dict[str, list[float]]] = {}

    @property
    def model_name(self) -> str:
        vt = "Peneloux VT" if self._use_vt else "Standard PR"
        return f"ThermoPack Peng-Robinson ({vt}, kij={self._kij})"

    def molar_weight(self, z_mol: tuple[float, float]) -> float:
        z = _normalize_z(z_mol)
        return z[0] * self._mw[0] + z[1] * self._mw[1]

    def mass_to_mole_fractions(self, w_mass: tuple[float, float]) -> tuple[float, float]:
        w0, w1 = max(0.0, float(w_mass[0])), max(0.0, float(w_mass[1]))
        if w0 + w1 <= 0.0:
            raise ValueError("Mass fractions sum to zero.")
        n0 = w0 / self._mw[0]
        n1 = w1 / self._mw[1]
        ntot = n0 + n1
        return (n0 / ntot, n1 / ntot)

    def mole_to_mass_fractions(self, z_mol: tuple[float, float]) -> tuple[float, float]:
        z = _normalize_z(z_mol)
        mw = self.molar_weight(z)
        return (z[0] * self._mw[0] / mw, z[1] * self._mw[1] / mw)

    def _build_state(
        self,
        T_k: float,
        P_pa: float,
        z: tuple[float, float],
        beta_v: float,
        x_liq: tuple[float, float],
        y_vap: tuple[float, float],
    ) -> ThermoState:
        with _THERMO_LOCK:
            pr = self._pr
            beta_v = float(np.clip(beta_v, 0.0, 1.0))
            beta_l = 1.0 - beta_v
            mw = self.molar_weight(z)  # g/mol == kg/kmol
            w_mass = self.mole_to_mass_fractions(z)

            h_mol = 0.0
            s_mol = 0.0
            v_mol = 0.0
            cp_mol: float | None = None

            if beta_l > 1e-12 and beta_v > 1e-12:
                phase: Literal["Liquid", "Vapor", "Two-Phase"] = "Two-Phase"
                x_vec = list(_normalize_z(x_liq))
                y_vec = list(_normalize_z(y_vap))
                hl, = pr.enthalpy(T_k, P_pa, x_vec, pr.LIQPH)
                hv, = pr.enthalpy(T_k, P_pa, y_vec, pr.VAPPH)
                sl, = pr.entropy(T_k, P_pa, x_vec, pr.LIQPH)
                sv, = pr.entropy(T_k, P_pa, y_vec, pr.VAPPH)
                vl, = pr.specific_volume(T_k, P_pa, x_vec, pr.LIQPH)
                vv, = pr.specific_volume(T_k, P_pa, y_vec, pr.VAPPH)
                h_mol = beta_l * float(hl) + beta_v * float(hv)
                s_mol = beta_l * float(sl) + beta_v * float(sv)
                v_mol = beta_l * float(vl) + beta_v * float(vv)
            elif beta_v >= 1.0 - 1e-12:
                phase = "Vapor"
                beta_v = 1.0
                beta_l = 0.0
                z_vec = list(z)
                hv, dhdt = pr.enthalpy(T_k, P_pa, z_vec, pr.VAPPH, dhdt=True)
                sv, = pr.entropy(T_k, P_pa, z_vec, pr.VAPPH)
                vv, = pr.specific_volume(T_k, P_pa, z_vec, pr.VAPPH)
                h_mol = float(hv)
                s_mol = float(sv)
                v_mol = float(vv)
                cp_mol = float(dhdt)
                x_liq = (0.0, 0.0)
                y_vap = z
            else:
                phase = "Liquid"
                beta_v = 0.0
                beta_l = 1.0
                z_vec = list(z)
                hl, dhdt = pr.enthalpy(T_k, P_pa, z_vec, pr.LIQPH, dhdt=True)
                sl, = pr.entropy(T_k, P_pa, z_vec, pr.LIQPH)
                vl, = pr.specific_volume(T_k, P_pa, z_vec, pr.LIQPH)
                h_mol = float(hl)
                s_mol = float(sl)
                v_mol = float(vl)
                cp_mol = float(dhdt)
                x_liq = z
                y_vap = (0.0, 0.0)

            # J/mol -> J/kg: multiply by (1000 g/kg) / (mw g/mol)
            factor_mol_to_kg = 1000.0 / mw
            h_j_kg = h_mol * factor_mol_to_kg
            s_j_kg_k = s_mol * factor_mol_to_kg
            rho_kg_m3 = (mw / 1000.0) / v_mol
            z_factor = (P_pa * v_mol) / (R_GAS * T_k)
            cp_j_kg_k = cp_mol * factor_mol_to_kg if cp_mol is not None else None

            return ThermoState(
                T_k=float(T_k),
                P_pa=float(P_pa),
                z_mol=z,
                w_mass=w_mass,
                molar_weight_g_mol=mw,
                vapor_fraction=beta_v,
                liquid_fraction=beta_l,
                phase=phase,
                h_j_kg=h_j_kg,
                s_j_kg_k=s_j_kg_k,
                h_j_mol=h_mol,
                s_j_mol_k=s_mol,
                rho_kg_m3=rho_kg_m3,
                v_m3_mol=v_mol,
                z_factor=z_factor,
                cp_j_kg_k=cp_j_kg_k,
                x_liq=(float(x_liq[0]), float(x_liq[1])),
                y_vap=(float(y_vap[0]), float(y_vap[1])),
            )

    def flash_tp(self, T_k: float, P_pa: float, z_mol: tuple[float, float]) -> ThermoState:
        z = _normalize_z(z_mol)
        if T_k < 50.0 or T_k > 2000.0 or P_pa <= 0.0:
            raise ValueError(f"T and P out of valid physical range (got T={T_k} K, P={P_pa} Pa).")
        with _THERMO_LOCK:
            res = self._pr.two_phase_tpflash(float(T_k), float(P_pa), list(z))
            x = (float(res.x[0]), float(res.x[1])) if res.betaL > 0 else (0.0, 0.0)
            y = (float(res.y[0]), float(res.y[1])) if res.betaV > 0 else (0.0, 0.0)
            return self._build_state(T_k, P_pa, z, float(res.betaV), x, y)

    def flash_ph(self, P_pa: float, h_j_kg: float, z_mol: tuple[float, float]) -> ThermoState:
        z = _normalize_z(z_mol)
        if P_pa <= 0.0:
            raise ValueError(f"Pressure must be positive (got P={P_pa} Pa).")
        mw = self.molar_weight(z)
        h_j_mol = float(h_j_kg) * (mw / 1000.0)
        with _THERMO_LOCK:
            res = self._pr.two_phase_phflash(float(P_pa), list(z), h_j_mol)
            x = (float(res.x[0]), float(res.x[1])) if res.betaL > 0 else (0.0, 0.0)
            y = (float(res.y[0]), float(res.y[1])) if res.betaV > 0 else (0.0, 0.0)
            return self._build_state(float(res.T), P_pa, z, float(res.betaV), x, y)

    def flash_ps(self, P_pa: float, s_j_kg_k: float, z_mol: tuple[float, float]) -> ThermoState:
        z = _normalize_z(z_mol)
        if P_pa <= 0.0:
            raise ValueError(f"Pressure must be positive (got P={P_pa} Pa).")
        mw = self.molar_weight(z)
        s_j_mol_k = float(s_j_kg_k) * (mw / 1000.0)
        with _THERMO_LOCK:
            res = self._pr.two_phase_psflash(float(P_pa), list(z), s_j_mol_k)
            x = (float(res.x[0]), float(res.x[1])) if res.betaL > 0 else (0.0, 0.0)
            y = (float(res.y[0]), float(res.y[1])) if res.betaV > 0 else (0.0, 0.0)
            return self._build_state(float(res.T), P_pa, z, float(res.betaV), x, y)

    def _is_pure(self, z: tuple[float, float]) -> bool:
        return z[0] > 1.0 - 1e-9 or z[1] > 1.0 - 1e-9

    def flash_tv(self, T_k: float, vapor_fraction: float, z_mol: tuple[float, float]) -> ThermoState:
        z = _normalize_z(z_mol)
        vf = float(vapor_fraction)
        if T_k < 50.0 or T_k > 2000.0:
            raise ValueError(f"Temperature out of range for TV flash (got T={T_k} K).")
        if vf < 0.0 or vf > 1.0:
            raise ValueError(f"Vapor fraction must be in [0, 1] (got {vf}).")
        with _THERMO_LOCK:
            if self._is_pure(z):
                p_sat, y_bub = self._pr.bubble_pressure(float(T_k), list(z))
                y_tuple = (float(y_bub[0]), float(y_bub[1]))
                return self._build_state(float(T_k), float(p_sat), z, vf, z, y_tuple)

            p_bub, y_bub = self._pr.bubble_pressure(float(T_k), list(z))
            p_dew, x_dew = self._pr.dew_pressure(float(T_k), list(z))
            if vf <= 1e-12:
                return self._build_state(float(T_k), float(p_bub), z, 0.0, z, (float(y_bub[0]), float(y_bub[1])))
            if vf >= 1.0 - 1e-12:
                return self._build_state(float(T_k), float(p_dew), z, 1.0, (float(x_dew[0]), float(x_dew[1])), z)

            def residual(p: float) -> float:
                res = self._pr.two_phase_tpflash(float(T_k), p, list(z))
                return float(res.betaV) - vf

            p_low, p_high = min(p_dew, p_bub), max(p_dew, p_bub)
            p_sol = float(brentq(residual, p_low, p_high, xtol=1e-3, rtol=1e-8))
            res = self._pr.two_phase_tpflash(float(T_k), p_sol, list(z))
            return self._build_state(
                float(T_k),
                p_sol,
                z,
                float(res.betaV),
                (float(res.x[0]), float(res.x[1])),
                (float(res.y[0]), float(res.y[1])),
            )

    def flash_pv(self, P_pa: float, vapor_fraction: float, z_mol: tuple[float, float]) -> ThermoState:
        z = _normalize_z(z_mol)
        vf = float(vapor_fraction)
        if P_pa <= 0.0:
            raise ValueError(f"Pressure must be positive (got P={P_pa} Pa).")
        if vf < 0.0 or vf > 1.0:
            raise ValueError(f"Vapor fraction must be in [0, 1] (got {vf}).")
        with _THERMO_LOCK:
            if self._is_pure(z):
                t_sat, y_bub = self._pr.bubble_temperature(float(P_pa), list(z))
                y_tuple = (float(y_bub[0]), float(y_bub[1]))
                return self._build_state(float(t_sat), float(P_pa), z, vf, z, y_tuple)

            t_bub, y_bub = self._pr.bubble_temperature(float(P_pa), list(z))
            t_dew, x_dew = self._pr.dew_temperature(float(P_pa), list(z))
            if vf <= 1e-12:
                return self._build_state(float(t_bub), float(P_pa), z, 0.0, z, (float(y_bub[0]), float(y_bub[1])))
            if vf >= 1.0 - 1e-12:
                return self._build_state(float(t_dew), float(P_pa), z, 1.0, (float(x_dew[0]), float(x_dew[1])), z)

            def residual(t: float) -> float:
                res = self._pr.two_phase_tpflash(t, float(P_pa), list(z))
                return float(res.betaV) - vf

            t_low, t_high = min(t_bub, t_dew), max(t_bub, t_dew)
            t_sol = float(brentq(residual, t_low, t_high, xtol=1e-5, rtol=1e-8))
            res = self._pr.two_phase_tpflash(t_sol, float(P_pa), list(z))
            return self._build_state(
                t_sol,
                float(P_pa),
                z,
                float(res.betaV),
                (float(res.x[0]), float(res.x[1])),
                (float(res.y[0]), float(res.y[1])),
            )

    def saturation_curve(
        self,
        component: Literal["NH3", "H2O"] = "NH3",
        t_min_k: float = 240.0,
        t_max_k: float | None = None,
        n_points: int = 80,
    ) -> dict[str, list[float]]:
        """Generate Peng-Robinson saturation envelope (T, P, h_liq, h_vap, s_liq, s_vap)."""
        idx = 1 if component == "NH3" else 2
        z = (1.0, 0.0) if component == "NH3" else (0.0, 1.0)
        tc = self._tc[idx - 1]
        if t_max_k is None or t_max_k >= tc:
            t_max_k = tc - 0.5
        cache_key = (component, round(t_min_k, 4), round(t_max_k, 4), int(n_points))
        if cache_key in self._sat_cache:
            return self._sat_cache[cache_key]
        temps = np.linspace(t_min_k, t_max_k, n_points)

        t_c_list: list[float] = []
        p_atm_list: list[float] = []
        p_bar_list: list[float] = []
        h_liq_kj_kg: list[float] = []
        h_vap_kj_kg: list[float] = []
        s_liq_kj_kg_k: list[float] = []
        s_vap_kj_kg_k: list[float] = []

        for t_k in temps:
            st_l = self.flash_tv(float(t_k), 0.0, z)
            st_v = self.flash_tv(float(t_k), 1.0, z)
            t_c_list.append(st_l.T_k - 273.15)
            p_atm_list.append(st_l.P_pa / 101325.0)
            p_bar_list.append(st_l.P_pa / 1e5)
            h_liq_kj_kg.append(st_l.h_j_kg / 1000.0)
            h_vap_kj_kg.append(st_v.h_j_kg / 1000.0)
            s_liq_kj_kg_k.append(st_l.s_j_kg_k / 1000.0)
            s_vap_kj_kg_k.append(st_v.s_j_kg_k / 1000.0)

        res = {
            "T_C": t_c_list,
            "P_atm": p_atm_list,
            "P_bar": p_bar_list,
            "h_liq_kJ_kg": h_liq_kj_kg,
            "h_vap_kJ_kg": h_vap_kj_kg,
            "s_liq_kJ_kgK": s_liq_kj_kg_k,
            "s_vap_kJ_kgK": s_vap_kj_kg_k,
        }
        self._sat_cache[cache_key] = res
        return res


_DEFAULT_ENGINE: ThermoPackPREngine | None = None


def get_default_thermo_engine() -> ThermoPackPREngine:
    """Return a singleton ThermoPackPREngine instance to avoid repeated DLL init overhead."""
    global _DEFAULT_ENGINE
    with _THERMO_LOCK:
        if _DEFAULT_ENGINE is None:
            _DEFAULT_ENGINE = ThermoPackPREngine()
        return _DEFAULT_ENGINE
