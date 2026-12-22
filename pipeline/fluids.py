"""Fluid property layer.

Model. Each species is a real pure fluid from CoolProp (HEOS, Helmholtz
equations of state; IAPWS-95 for water). A gas mixture is the Gibbs-Dalton
mixture: every species is evaluated at its partial pressure x_i * p and the
molar properties are mole-fraction weighted. The mixture entropy therefore
contains the mixing term automatically.

Common reference state. Every species uses the same convention, so that
enthalpy and entropy are comparable across species and across reacting
streams:

    h(T, p) = h_f(298.15 K) + [h_CP(T, p) - h_CP(298.15 K, ideal-gas limit)]
    s(T, p) = s0(298.15 K, 1 bar) + R ln(P_STD / P_IDEAL) + [s_CP(T, p) - s_CP(298.15 K, ideal-gas limit)]

where h_CP and s_CP are CoolProp values and the ideal-gas limit is evaluated
at P_IDEAL_LIMIT_PA. h_f and s0 are the NIST values in data/species.json.

Water below its saturation pressure is a real vapour. When the partial
pressure of water reaches the saturation pressure at the stream temperature
(for example at the dead state with flue-gas composition), the species is
treated as a hypothetical ideal-gas vapour. This matches the gas-phase basis
of the Szargut H2O(g) chemical exergy and avoids a liquid phase in a gas
mixture. Phase change is handled explicitly elsewhere (condensers, IAC).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import CoolProp
from CoolProp import AbstractState
from scipy.optimize import brentq

from pipeline.constants import (
    P_IDEAL_LIMIT_PA,
    P_STD_PA,
    R_KJ_PER_KMOL_K,
    T_SEARCH_MAX_K,
    T_SEARCH_MIN_K,
    T_STD_K,
)

_DATA_PATH = Path(__file__).parent / "data" / "species.json"
_RAW = json.loads(_DATA_PATH.read_text(encoding="utf-8"))

# Species order is defined by data/species.json, so new species need data only.
SPECIES: tuple[str, ...] = tuple(_RAW["species"])

ATOMIC_MASS: dict[str, float] = {
    k: v for k, v in _RAW["atomic_masses_kg_per_kmol"].items() if k != "source"
}
LHV_CH4_KJ_PER_KG: float = _RAW["lhv_ch4_kJ_per_kg"]["value"]

ATOMS: dict[str, dict[str, int]] = {s: dict(_RAW["species"][s]["atoms"]) for s in SPECIES}
MOLAR_MASS: dict[str, float] = {
    s: sum(ATOMIC_MASS[el] * n for el, n in ATOMS[s].items()) for s in SPECIES
}


def _formation_enthalpies() -> dict[str, float]:
    h = {}
    for s in SPECIES:
        v = _RAW["species"][s]["h_f_kJ_per_kmol"]
        if v != "derived_from_lhv":
            h[s] = float(v)
    # CH4 + 2 O2 -> CO2 + 2 H2O(g): delta_H = -LHV * M_CH4.
    h["CH4"] = h["CO2"] + 2.0 * h["H2O"] + LHV_CH4_KJ_PER_KG * MOLAR_MASS["CH4"]
    return h


H_FORMATION: dict[str, float] = _formation_enthalpies()
S_STANDARD: dict[str, float] = {s: float(_RAW["species"][s]["s0_kJ_per_kmol_K"]) for s in SPECIES}
_COOLPROP_NAME: dict[str, str] = {s: _RAW["species"][s]["coolprop"] for s in SPECIES}


@dataclass(frozen=True)
class Composition:
    """Mole fractions aligned with SPECIES."""

    x: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.x) != len(SPECIES):
            raise ValueError("composition length must match SPECIES")
        if any(v < 0.0 for v in self.x):
            raise ValueError("negative mole fraction")
        if abs(sum(self.x) - 1.0) > 1e-12:
            raise ValueError(f"mole fractions sum to {sum(self.x)!r}, not 1")

    @staticmethod
    def from_moles(moles: dict[str, float]) -> "Composition":
        unknown = set(moles) - set(SPECIES)
        if unknown:
            raise KeyError(f"unknown species: {sorted(unknown)}")
        total = sum(moles.values())
        if total <= 0.0:
            raise ValueError("total moles must be positive")
        return Composition(tuple(moles.get(s, 0.0) / total for s in SPECIES))

    def get(self, species: str) -> float:
        return self.x[SPECIES.index(species)]

    def as_dict(self) -> dict[str, float]:
        return {s: v for s, v in zip(SPECIES, self.x) if v > 0.0}

    @property
    def molar_mass(self) -> float:
        """kg/kmol."""
        return sum(v * MOLAR_MASS[s] for s, v in zip(SPECIES, self.x))


DRY_AIR = Composition.from_moles({"N2": 0.79, "O2": 0.21})
PURE_CH4 = Composition.from_moles({"CH4": 1.0})


@lru_cache(maxsize=None)
def _state(species: str) -> AbstractState:
    return AbstractState("HEOS", _COOLPROP_NAME[species])


def _cp_hs(species: str, T: float, p: float) -> tuple[float, float]:
    st = _state(species)
    st.update(CoolProp.PT_INPUTS, p, T)
    return st.hmolar(), st.smolar()


@lru_cache(maxsize=None)
def _reference(species: str) -> tuple[float, float]:
    """CoolProp h and s at 298.15 K in the ideal-gas limit."""
    return _cp_hs(species, T_STD_K, P_IDEAL_LIMIT_PA)


@lru_cache(maxsize=None)
def _water_critical_t() -> float:
    return _state("H2O").T_critical()


def _is_real_vapour(species: str, T: float, p: float) -> bool:
    """True when the real-fluid branch is a gas-phase state."""
    if species != "H2O":
        return True
    if T >= _water_critical_t():
        return True
    st = _state("H2O")
    st.update(CoolProp.QT_INPUTS, 1.0, T)
    return p < st.p()


def species_h(species: str, T: float, p: float) -> float:
    """Molar enthalpy including formation enthalpy, kJ/kmol, at partial pressure p."""
    p_eff = p if _is_real_vapour(species, T, p) else P_IDEAL_LIMIT_PA
    h_cp, _ = _cp_hs(species, T, p_eff)
    h_ref, _ = _reference(species)
    return H_FORMATION[species] + h_cp - h_ref


def species_s(species: str, T: float, p: float) -> float:
    """Absolute molar entropy, kJ/(kmol K), at partial pressure p."""
    real = _is_real_vapour(species, T, p)
    p_eff = p if real else P_IDEAL_LIMIT_PA
    _, s_cp = _cp_hs(species, T, p_eff)
    _, s_ref = _reference(species)
    s = (
        S_STANDARD[species]
        + R_KJ_PER_KMOL_K * math.log(P_STD_PA / P_IDEAL_LIMIT_PA)
        + s_cp
        - s_ref
    )
    if not real:
        s -= R_KJ_PER_KMOL_K * math.log(p / P_IDEAL_LIMIT_PA)
    return s


def mixture_h(comp: Composition, T: float, p: float) -> float:
    """Molar enthalpy of the mixture, kJ/kmol."""
    return sum(
        xi * species_h(s, T, xi * p) for s, xi in zip(SPECIES, comp.x) if xi > 0.0
    )


def mixture_s(comp: Composition, T: float, p: float) -> float:
    """Molar entropy of the mixture including mixing, kJ/(kmol K)."""
    return sum(
        xi * species_s(s, T, xi * p) for s, xi in zip(SPECIES, comp.x) if xi > 0.0
    )


def temperature_from_h(comp: Composition, p: float, h: float) -> float:
    """Invert mixture_h for temperature at fixed p, K."""
    f = lambda T: mixture_h(comp, T, p) - h
    return _bracketed_root(f, T_SEARCH_MIN_K, T_SEARCH_MAX_K, "enthalpy")


def temperature_from_s(comp: Composition, p: float, s: float) -> float:
    """Invert mixture_s for temperature at fixed p, K."""
    f = lambda T: mixture_s(comp, T, p) - s
    return _bracketed_root(f, T_SEARCH_MIN_K, T_SEARCH_MAX_K, "entropy")


def _bracketed_root(f, lo: float, hi: float, what: str) -> float:
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0.0:
        raise ValueError(
            f"{what} outside the supported temperature range "
            f"[{lo:.0f}, {hi:.0f}] K"
        )
    return brentq(f, lo, hi, xtol=1e-12, rtol=1e-14, maxiter=200)
