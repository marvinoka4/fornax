"""Streams, component balances and generic component models.

Sign and unit conventions: kmol/s, kg/s, kW, K, Pa. Work is counted as
power into (work_in) or out of (work_out) the component. Heat leaves only to
the environment at T0 (heat_loss), so it carries no exergy. Heat exchange
between streams is internal to a single component.

Irreversibility is computed by two independent routes:

    exergy balance      I_a = sum Ex_in - sum Ex_out + W_in - W_out
    entropy generation  I_b = T0 * S_gen,  S_gen = sum S_out - sum S_in + Q_loss / T0

For components without chemical reaction the two agree to floating-point
precision. For the combustor they differ by the Szargut reference-environment
defect (see exergy.reference_consistency_defect).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

from pipeline.exergy import (
    DEFAULT_ENV,
    Environment,
    chemical_exergy,
    physical_exergy,
)
from pipeline.fluids import (
    SPECIES,
    Composition,
    mixture_h,
    mixture_s,
    temperature_from_h,
    temperature_from_s,
)


@dataclass(frozen=True)
class Stream:
    """A gas stream of fixed composition."""

    name: str
    comp: Composition
    n_dot: float  # kmol/s
    T: float  # K
    p: float  # Pa

    def __post_init__(self) -> None:
        if not self.n_dot > 0.0:
            raise ValueError(f"stream {self.name!r}: molar flow must be positive")

    @property
    def m_dot(self) -> float:
        """kg/s."""
        return self.n_dot * self.comp.molar_mass

    @cached_property
    def h_molar(self) -> float:
        return mixture_h(self.comp, self.T, self.p)

    @cached_property
    def s_molar(self) -> float:
        return mixture_s(self.comp, self.T, self.p)

    @property
    def H(self) -> float:
        """Enthalpy flow including formation enthalpy, kW."""
        return self.n_dot * self.h_molar

    @property
    def S(self) -> float:
        """Entropy flow, kW/K."""
        return self.n_dot * self.s_molar

    def ex_ph(self, env: Environment = DEFAULT_ENV) -> float:
        return self.n_dot * physical_exergy(self.comp, self.T, self.p, env)

    def ex_ch(self, env: Environment = DEFAULT_ENV) -> float:
        return self.n_dot * chemical_exergy(self.comp, env)

    def ex(self, env: Environment = DEFAULT_ENV) -> float:
        return self.ex_ph(env) + self.ex_ch(env)


@dataclass(frozen=True)
class ComponentResult:
    """Steady-state balance of one component."""

    name: str
    inlets: tuple[Stream, ...]
    outlets: tuple[Stream, ...]
    work_in: float = 0.0  # kW
    work_out: float = 0.0  # kW
    heat_loss: float = 0.0  # kW to the environment at T0
    heat_in: float = 0.0  # kW absorbed from a reservoir at heat_in_T (e.g. chilled water)
    heat_in_T: float | None = None  # K
    heat_out: float = 0.0  # kW delivered to a reservoir at heat_out_T
    heat_out_T: float | None = None  # K
    env: Environment = DEFAULT_ENV
    reacting: bool = False  # True when species change (combustion)
    notes: dict = field(default_factory=dict)

    # --- residuals -------------------------------------------------------
    @property
    def mass_residual(self) -> float:
        """kg/s, inflow minus outflow."""
        return sum(s.m_dot for s in self.inlets) - sum(s.m_dot for s in self.outlets)

    @property
    def energy_residual(self) -> float:
        """kW, energy in minus energy out."""
        return (
            sum(s.H for s in self.inlets)
            + self.work_in
            + self.heat_in
            - sum(s.H for s in self.outlets)
            - self.work_out
            - self.heat_loss
            - self.heat_out
        )

    # --- exergy ----------------------------------------------------------
    @property
    def heat_in_exergy(self) -> float:
        """Exergy carried by heat absorbed from the reservoir, kW (negative below T0)."""
        if self.heat_in == 0.0:
            return 0.0
        return self.heat_in * (1.0 - self.env.T0 / self.heat_in_T)

    @property
    def heat_out_exergy(self) -> float:
        """Exergy carried by heat delivered to the reservoir, kW (negative below T0)."""
        if self.heat_out == 0.0:
            return 0.0
        return self.heat_out * (1.0 - self.env.T0 / self.heat_out_T)

    @property
    def exergy_in(self) -> float:
        return (
            sum(s.ex(self.env) for s in self.inlets)
            + self.work_in
            + max(self.heat_in_exergy, 0.0)
            + max(-self.heat_out_exergy, 0.0)
        )

    @property
    def exergy_out(self) -> float:
        return (
            sum(s.ex(self.env) for s in self.outlets)
            + self.work_out
            + max(self.heat_out_exergy, 0.0)
            + max(-self.heat_in_exergy, 0.0)
        )

    @property
    def irreversibility(self) -> float:
        """I_k by exergy balance, kW."""
        return self.exergy_in - self.exergy_out

    @property
    def entropy_generation(self) -> float:
        """kW/K."""
        return (
            sum(s.S for s in self.outlets)
            - sum(s.S for s in self.inlets)
            + self.heat_loss / self.env.T0
            + (self.heat_out / self.heat_out_T if self.heat_out else 0.0)
            - (self.heat_in / self.heat_in_T if self.heat_in else 0.0)
        )

    @property
    def irreversibility_entropy(self) -> float:
        """I_k = T0 S_gen, kW."""
        return self.env.T0 * self.entropy_generation

    @property
    def route_difference(self) -> float:
        """Exergy-balance route minus entropy-generation route, kW."""
        return self.irreversibility - self.irreversibility_entropy

    @property
    def exergetic_efficiency(self) -> float:
        """1 - I_k / exergy supplied (stream exergy in plus work in)."""
        supplied = self.exergy_in
        return 1.0 - self.irreversibility / supplied if supplied > 0.0 else float("nan")


# --- builders -------------------------------------------------------------


def _same_stream(name: str, like: Stream, T: float, p: float) -> Stream:
    return Stream(name, like.comp, like.n_dot, T, p)


def compressor(
    name: str,
    inlet: Stream,
    p_out: float,
    eta_is: float,
    env: Environment = DEFAULT_ENV,
    outlet_name: str | None = None,
) -> ComponentResult:
    """Adiabatic compressor with isentropic efficiency eta_is."""
    if not p_out > inlet.p:
        raise ValueError("compressor outlet pressure must exceed inlet pressure")
    if not 0.0 < eta_is <= 1.0:
        raise ValueError("isentropic efficiency must be in (0, 1]")
    t_s = temperature_from_s(inlet.comp, p_out, inlet.s_molar)
    h_s = mixture_h(inlet.comp, t_s, p_out)
    h_out = inlet.h_molar + (h_s - inlet.h_molar) / eta_is
    t_out = temperature_from_h(inlet.comp, p_out, h_out)
    out = _same_stream(outlet_name or f"{name} outlet", inlet, t_out, p_out)
    work = inlet.n_dot * (h_out - inlet.h_molar)
    return ComponentResult(name, (inlet,), (out,), work_in=work, env=env)


def turbine(
    name: str,
    inlet: Stream,
    p_out: float,
    eta_is: float,
    env: Environment = DEFAULT_ENV,
    outlet_name: str | None = None,
) -> ComponentResult:
    """Adiabatic turbine with isentropic efficiency eta_is."""
    if not p_out < inlet.p:
        raise ValueError("turbine outlet pressure must be below inlet pressure")
    if not 0.0 < eta_is <= 1.0:
        raise ValueError("isentropic efficiency must be in (0, 1]")
    t_s = temperature_from_s(inlet.comp, p_out, inlet.s_molar)
    h_s = mixture_h(inlet.comp, t_s, p_out)
    h_out = inlet.h_molar - eta_is * (inlet.h_molar - h_s)
    t_out = temperature_from_h(inlet.comp, p_out, h_out)
    out = _same_stream(outlet_name or f"{name} outlet", inlet, t_out, p_out)
    work = inlet.n_dot * (inlet.h_molar - h_out)
    return ComponentResult(name, (inlet,), (out,), work_out=work, env=env)


def mixer(
    name: str,
    inlets: tuple[Stream, ...],
    p_out: float,
    env: Environment = DEFAULT_ENV,
    outlet_name: str | None = None,
) -> ComponentResult:
    """Adiabatic mixing of streams to pressure p_out."""
    n_total = sum(s.n_dot for s in inlets)
    moles = {sp: 0.0 for sp in SPECIES}
    for s in inlets:
        for sp, x in zip(SPECIES, s.comp.x):
            moles[sp] += s.n_dot * x
    comp = Composition.from_moles(moles)
    h_total = sum(s.H for s in inlets)
    t_out = temperature_from_h(comp, p_out, h_total / n_total)
    out = Stream(outlet_name or f"{name} outlet", comp, n_total, t_out, p_out)
    return ComponentResult(name, tuple(inlets), (out,), env=env)


def heat_exchanger(
    name: str,
    hot_in: Stream,
    cold_in: Stream,
    duty: float,
    dp_hot: float = 0.0,
    dp_cold: float = 0.0,
    env: Environment = DEFAULT_ENV,
) -> ComponentResult:
    """Adiabatic two-stream heat exchanger transferring a given duty, kW.

    No temperature-cross check is made here. A cross shows up as a negative
    entropy generation, which the verification suite rejects.
    """
    p_hot = hot_in.p - dp_hot
    p_cold = cold_in.p - dp_cold
    h_hot = hot_in.h_molar - duty / hot_in.n_dot
    h_cold = cold_in.h_molar + duty / cold_in.n_dot
    hot_out = _same_stream(
        f"{name} hot outlet", hot_in, temperature_from_h(hot_in.comp, p_hot, h_hot), p_hot
    )
    cold_out = _same_stream(
        f"{name} cold outlet",
        cold_in,
        temperature_from_h(cold_in.comp, p_cold, h_cold),
        p_cold,
    )
    return ComponentResult(name, (hot_in, cold_in), (hot_out, cold_out), env=env)


def power_conversion_loss(
    name: str, work_in: float, efficiency: float, env: Environment = DEFAULT_ENV
) -> ComponentResult:
    """Motor, generator or mechanical drive: work in, work out, rest to heat."""
    if not 0.0 < efficiency <= 1.0:
        raise ValueError("efficiency must be in (0, 1]")
    return ComponentResult(
        name,
        (),
        (),
        work_in=work_in,
        work_out=work_in * efficiency,
        heat_loss=work_in * (1.0 - efficiency),
        env=env,
    )
