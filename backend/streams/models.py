"""Data models and thermodynamic flash execution for MaterialStream and EnergyStream."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from thermodynamics.engine import ThermoEngine, ThermoState

StreamSpecType = Literal["TP", "TV", "PV", "PH", "PS", "CALCULATED"]
VarOrigin = Literal["specified", "calculated", "unknown"]


@dataclass
class MaterialStream:
    """Represents a material stream with specifications, thermodynamic state, and provenance."""

    id: str
    name: str
    spec_type: StreamSpecType = "CALCULATED"
    composition_mol: tuple[float, float] = (1.0, 0.0)  # (NH3, H2O)
    mass_flow_kg_s: float | None = None
    molar_flow_mol_s: float | None = None
    T_k: float | None = None
    P_pa: float | None = None
    vapor_fraction: float | None = None
    h_j_kg: float | None = None
    s_j_kg_k: float | None = None

    state: ThermoState | None = None
    status: Literal["specified", "calculated", "unknown", "error"] = "unknown"
    error_message: str | None = None
    variable_status: dict[str, VarOrigin] = field(default_factory=dict)

    @property
    def volumetric_flow_m3_s(self) -> float | None:
        if self.state is None or self.mass_flow_kg_s is None or self.state.rho_kg_m3 <= 0:
            return None
        return self.mass_flow_kg_s / self.state.rho_kg_m3

    @property
    def energy_flow_kw(self) -> float | None:
        if self.state is None or self.mass_flow_kg_s is None:
            return None
        return (self.mass_flow_kg_s * self.state.h_j_kg) / 1000.0

    def is_source_specified(self) -> bool:
        return self.spec_type != "CALCULATED"

    def clear_calculated(self) -> None:
        if self.spec_type == "CALCULATED":
            self.T_k = None
            self.P_pa = None
            self.vapor_fraction = None
            self.h_j_kg = None
            self.s_j_kg_k = None
            self.mass_flow_kg_s = None
            self.molar_flow_mol_s = None
            self.status = "unknown"
        self.state = None
        self.error_message = None

    def _sync_flows(self, mw_g_mol: float) -> None:
        if self.mass_flow_kg_s is not None:
            self.molar_flow_mol_s = (self.mass_flow_kg_s * 1000.0) / mw_g_mol
        elif self.molar_flow_mol_s is not None:
            self.mass_flow_kg_s = (self.molar_flow_mol_s * mw_g_mol) / 1000.0

    def flash(self, thermo: ThermoEngine, origin: VarOrigin = "calculated") -> ThermoState:
        """Compute full thermodynamic state from active stream specifications."""
        z = self.composition_mol
        mw = thermo.molar_weight(z)
        self._sync_flows(mw)

        if self.spec_type == "TP":
            if self.T_k is None or self.P_pa is None:
                raise ValueError(f"Stream '{self.name}' requires T and P for TP flash.")
            st = thermo.flash_tp(self.T_k, self.P_pa, z)
            self.variable_status = {
                "T": "specified",
                "P": "specified",
                "vapor_fraction": "calculated",
                "h": "calculated",
                "s": "calculated",
                "mass_flow": "specified" if self.mass_flow_kg_s is not None else "unknown",
            }
        elif self.spec_type == "TV":
            if self.T_k is None or self.vapor_fraction is None:
                raise ValueError(f"Stream '{self.name}' requires T and vapor_fraction for TV flash.")
            st = thermo.flash_tv(self.T_k, self.vapor_fraction, z)
            self.variable_status = {
                "T": "specified",
                "P": "calculated",
                "vapor_fraction": "specified",
                "h": "calculated",
                "s": "calculated",
                "mass_flow": "specified" if self.mass_flow_kg_s is not None else "unknown",
            }
        elif self.spec_type == "PV":
            if self.P_pa is None or self.vapor_fraction is None:
                raise ValueError(f"Stream '{self.name}' requires P and vapor_fraction for PV flash.")
            st = thermo.flash_pv(self.P_pa, self.vapor_fraction, z)
            self.variable_status = {
                "T": "calculated",
                "P": "specified",
                "vapor_fraction": "specified",
                "h": "calculated",
                "s": "calculated",
                "mass_flow": "specified" if self.mass_flow_kg_s is not None else "unknown",
            }
        elif self.spec_type == "PH":
            if self.P_pa is None or self.h_j_kg is None:
                raise ValueError(f"Stream '{self.name}' requires P and h for PH flash.")
            st = thermo.flash_ph(self.P_pa, self.h_j_kg, z)
            self.variable_status = {
                "T": "calculated",
                "P": origin,
                "vapor_fraction": "calculated",
                "h": origin,
                "s": "calculated",
                "mass_flow": origin,
            }
        elif self.spec_type == "PS":
            if self.P_pa is None or self.s_j_kg_k is None:
                raise ValueError(f"Stream '{self.name}' requires P and s for PS flash.")
            st = thermo.flash_ps(self.P_pa, self.s_j_kg_k, z)
            self.variable_status = {
                "T": "calculated",
                "P": origin,
                "vapor_fraction": "calculated",
                "h": "calculated",
                "s": origin,
                "mass_flow": origin,
            }
        else:
            # CALCULATED stream populated by upstream unit operation via P & h
            if self.P_pa is None or self.h_j_kg is None:
                raise ValueError(f"Calculated stream '{self.name}' has no P/h state yet.")
            st = thermo.flash_ph(self.P_pa, self.h_j_kg, z)
            self.variable_status = {
                "T": "calculated",
                "P": "calculated",
                "vapor_fraction": "calculated",
                "h": "calculated",
                "s": "calculated",
                "mass_flow": "calculated" if self.mass_flow_kg_s is not None else "unknown",
            }

        self.state = st
        self.T_k = st.T_k
        self.P_pa = st.P_pa
        self.vapor_fraction = st.vapor_fraction
        self.h_j_kg = st.h_j_kg
        self.s_j_kg_k = st.s_j_kg_k
        self.status = "specified" if self.spec_type != "CALCULATED" else "calculated"
        self.error_message = None
        return st

    def set_from_state(
        self,
        state: ThermoState,
        mass_flow_kg_s: float,
        composition_mol: tuple[float, float] | None = None,
    ) -> None:
        """Populate a calculated downstream stream directly from a ThermoState."""
        if composition_mol is not None:
            self.composition_mol = composition_mol
        self.state = state
        self.T_k = state.T_k
        self.P_pa = state.P_pa
        self.vapor_fraction = state.vapor_fraction
        self.h_j_kg = state.h_j_kg
        self.s_j_kg_k = state.s_j_kg_k
        self.mass_flow_kg_s = float(mass_flow_kg_s)
        self.molar_flow_mol_s = (self.mass_flow_kg_s * 1000.0) / state.molar_weight_g_mol
        self.status = "calculated"
        self.error_message = None
        self.variable_status = {
            "T": "calculated",
            "P": "calculated",
            "vapor_fraction": "calculated",
            "h": "calculated",
            "s": "calculated",
            "mass_flow": "calculated",
        }

    def to_result_dict(self) -> dict:
        st = self.state
        return {
            "id": self.id,
            "name": self.name,
            "spec_type": self.spec_type,
            "status": self.status,
            "error_message": self.error_message,
            "T_k": self.T_k,
            "T_c": (self.T_k - 273.15) if self.T_k is not None else None,
            "P_pa": self.P_pa,
            "P_atm": (self.P_pa / 101325.0) if self.P_pa is not None else None,
            "P_bar": (self.P_pa / 1e5) if self.P_pa is not None else None,
            "mass_flow_kg_s": self.mass_flow_kg_s,
            "mass_flow_g_s": (self.mass_flow_kg_s * 1000.0) if self.mass_flow_kg_s is not None else None,
            "molar_flow_mol_s": self.molar_flow_mol_s,
            "volumetric_flow_m3_s": self.volumetric_flow_m3_s,
            "enthalpy_kj_kg": (st.h_j_kg / 1000.0) if st else None,
            "entropy_kj_kg_k": (st.s_j_kg_k / 1000.0) if st else None,
            "density_kg_m3": st.rho_kg_m3 if st else None,
            "molar_volume_m3_mol": st.v_m3_mol if st else None,
            "z_factor": st.z_factor if st else None,
            "cp_kj_kg_k": (st.cp_j_kg_k / 1000.0) if (st and st.cp_j_kg_k is not None) else None,
            "vapor_fraction": st.vapor_fraction if st else self.vapor_fraction,
            "phase": st.phase if st else None,
            "composition_mol": {"NH3": self.composition_mol[0], "H2O": self.composition_mol[1]},
            "composition_mass": (
                {"NH3": st.w_mass[0], "H2O": st.w_mass[1]} if st else None
            ),
            "energy_flow_kw": self.energy_flow_kw,
            "variable_status": self.variable_status,
        }


@dataclass
class EnergyStream:
    """Represents an energy/work/heat stream connected to a unit operation."""

    id: str
    name: str
    power_kw: float | None = None
    status: Literal["specified", "calculated", "unknown", "error"] = "unknown"

    def to_result_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "power_kw": self.power_kw,
            "power_kcal_h": (self.power_kw * 859.84522785899) if self.power_kw is not None else None,
            "status": self.status,
        }
