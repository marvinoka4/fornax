"""Water and steam streams on the same reference frame as the gas streams.

Properties come from CoolProp (IAPWS-95). Enthalpy and entropy use the same
convention as fluids.py, so a water stream and a gas stream containing H2O
share one energy and entropy scale and mass can move between them:

    h = H_f(H2O, gas, 298.15 K) + [h_CP(T, p) - h_CP(298.15 K, ideal-gas limit)]

Exergy is evaluated as Ex = n [g(T, p) - mu0] with g = h - T0 s and
mu0 = g_gas(T0, P0) - ex_ch(H2O, gas). This ties liquid water to the supplied
H2O(g) chemical exergy. It is split into a physical part, relative to liquid
water at (T0, P0), and the chemical exergy of that liquid.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import CoolProp
from CoolProp import AbstractState

from pipeline.constants import P_IDEAL_LIMIT_PA, P_STD_PA, R_KJ_PER_KMOL_K
from pipeline.exergy import DEFAULT_ENV, EX_CH_STANDARD, Environment
from pipeline.fluids import (
    H_FORMATION,
    MOLAR_MASS,
    S_STANDARD,
    _reference,
    species_h,
    species_s,
)

_M = MOLAR_MASS["H2O"]


@lru_cache(maxsize=None)
def _water() -> AbstractState:
    return AbstractState("HEOS", "Water")


def _shift() -> tuple[float, float]:
    """Offsets mapping CoolProp molar h and s to the common frame."""
    h_ref, s_ref = _reference("H2O")
    h_off = H_FORMATION["H2O"] - h_ref
    s_off = S_STANDARD["H2O"] + R_KJ_PER_KMOL_K * math.log(P_STD_PA / P_IDEAL_LIMIT_PA) - s_ref
    return h_off, s_off


def _common(h_cp: float, s_cp: float) -> tuple[float, float]:
    h_off, s_off = _shift()
    return h_cp + h_off, s_cp + s_off


def saturation_pressure(T: float) -> float:
    st = _water()
    st.update(CoolProp.QT_INPUTS, 1.0, T)
    return st.p()


def triple_point_pressure() -> float:
    """Triple-point pressure of water, Pa (CoolProp, IAPWS-95)."""
    return _water().keyed_output(CoolProp.iP_triple)


def saturation_temperature(p: float) -> float:
    st = _water()
    st.update(CoolProp.PQ_INPUTS, p, 1.0)
    return st.T()


@dataclass(frozen=True)
class WaterStream:
    """Water or steam, molar basis, common reference frame."""

    name: str
    n_dot: float  # kmol/s
    T: float  # K
    p: float  # Pa
    h_molar: float  # kJ/kmol
    s_molar: float  # kJ/(kmol K)
    quality: float  # vapour fraction, 0 liquid, 1 vapour, -1 when single phase outside dome

    def __post_init__(self) -> None:
        if not self.n_dot > 0.0:
            raise ValueError(f"stream {self.name!r}: molar flow must be positive")

    @property
    def m_dot(self) -> float:
        return self.n_dot * _M

    @property
    def H(self) -> float:
        return self.n_dot * self.h_molar

    @property
    def S(self) -> float:
        return self.n_dot * self.s_molar

    # --- constructors --------------------------------------------------
    @staticmethod
    def _from_state(name: str, n_dot: float) -> "WaterStream":
        st = _water()
        h, s = _common(st.hmolar(), st.smolar())
        try:
            q = st.Q()
        except Exception:
            q = -1.0
        if q is None or not (0.0 <= q <= 1.0):
            q = -1.0
        return WaterStream(name, n_dot, st.T(), st.p(), h, s, q)

    @staticmethod
    def from_pT(name: str, n_dot: float, p: float, T: float) -> "WaterStream":
        _water().update(CoolProp.PT_INPUTS, p, T)
        return WaterStream._from_state(name, n_dot)

    @staticmethod
    def from_px(name: str, n_dot: float, p: float, x: float) -> "WaterStream":
        _water().update(CoolProp.PQ_INPUTS, p, x)
        return WaterStream._from_state(name, n_dot)

    @staticmethod
    def from_ph(name: str, n_dot: float, p: float, h_molar: float) -> "WaterStream":
        h_off, _ = _shift()
        _water().update(CoolProp.HmolarP_INPUTS, h_molar - h_off, p)
        return WaterStream._from_state(name, n_dot)

    @staticmethod
    def from_ps(name: str, n_dot: float, p: float, s_molar: float) -> "WaterStream":
        _, s_off = _shift()
        _water().update(CoolProp.PSmolar_INPUTS, p, s_molar - s_off)
        return WaterStream._from_state(name, n_dot)

    def with_flow(self, name: str, n_dot: float) -> "WaterStream":
        return WaterStream(name, n_dot, self.T, self.p, self.h_molar, self.s_molar, self.quality)

    # --- exergy --------------------------------------------------------
    def _dead_liquid(self, env: Environment) -> tuple[float, float]:
        ref = WaterStream.from_pT("ref", 1.0, env.P0, env.T0)
        return ref.h_molar, ref.s_molar

    def ex_ph(self, env: Environment = DEFAULT_ENV) -> float:
        h0, s0 = self._dead_liquid(env)
        return self.n_dot * ((self.h_molar - h0) - env.T0 * (self.s_molar - s0))

    def ex_ch(self, env: Environment = DEFAULT_ENV) -> float:
        h0, s0 = self._dead_liquid(env)
        g_liq = h0 - env.T0 * s0
        g_gas = species_h("H2O", env.T0, env.P0) - env.T0 * species_s("H2O", env.T0, env.P0)
        return self.n_dot * (g_liq - (g_gas - EX_CH_STANDARD["H2O"]))

    def ex(self, env: Environment = DEFAULT_ENV) -> float:
        return self.ex_ph(env) + self.ex_ch(env)
