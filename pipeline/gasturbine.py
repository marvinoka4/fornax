"""Shared gas-turbine (Brayton) core.

Station numbering: 1 compressor inlet, 2 compressor outlet, 3 turbine inlet
(combustor outlet), 4 turbine outlet (exhaust). The fuel is compressed from
P_fuel_in to P_fuel_out before entering the combustor.

Net electrical output (single definition used everywhere):

    W_net = (W_turbine - W_air_compressor) * eta_mech_gen
            - W_fuel_compressor / eta_motor

Thermal efficiency is W_net / (m_fuel * LHV). The balance is solved for the
fuel flow that gives the set turbine inlet temperature, and optionally for
the air flow that gives a target net output.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from scipy.optimize import brentq

from pipeline.combustion import (
    COMBUSTIBLE,
    complete_combustion,
    mixture_lhv_molar,
    mixture_oxygen_required,
)
from pipeline.components import (
    ComponentResult,
    Stream,
    compressor,
    power_conversion_loss,
    turbine,
)
from pipeline.errors import ConvergenceError, InfeasibleCaseError
from pipeline.exergy import Environment
from pipeline.fluids import ATOMS, DRY_AIR, PURE_CH4, SPECIES, Composition

T_C_TO_K = 273.15


@dataclass(frozen=True)
class GasTurbineInputs:
    """Inputs of the shared core. Temperatures in K, pressures in Pa."""

    T_amb: float
    P_amb: float
    pressure_ratio: float
    TIT: float
    eta_ac: float
    eta_fc: float
    eta_gt: float
    eta_comb: float
    dp_comb_fraction: float
    p_exhaust: float
    eta_mech_gen: float
    eta_motor: float
    T_fuel: float
    P_fuel_in: float
    P_fuel_out: float
    n_air: float = 1.0  # kmol/s
    air: Composition = DRY_AIR
    fuel: Composition = PURE_CH4
    T_inlet: float | None = None  # compressor inlet T if different from ambient (IAC)

    @property
    def env(self) -> Environment:
        return Environment(self.T_amb, self.P_amb)

    @property
    def inlet_temperature(self) -> float:
        return self.T_amb if self.T_inlet is None else self.T_inlet


@dataclass(frozen=True)
class GasTurbineResult:
    inputs: GasTurbineInputs
    streams: dict[str, Stream]
    components: tuple[ComponentResult, ...]
    W_turbine: float
    W_air_compressor: float
    W_fuel_compressor: float
    W_net: float
    fuel_lhv_power: float  # kW
    eta_thermal: float
    exergy_fuel: float  # kW, fuel stream exergy at supply conditions
    exergy_air: float  # kW
    exergy_exhaust: float  # kW, total exergy leaving with the exhaust
    flags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def env(self) -> Environment:
        return self.inputs.env

    @property
    def total_irreversibility(self) -> float:
        return sum(c.irreversibility for c in self.components)

    @property
    def eta_exergy(self) -> float:
        """Headline exergy efficiency: W_net over total exergy input (fuel plus air)."""
        return self.W_net / (self.exergy_fuel + self.exergy_air)

    @property
    def eta_exergy_fuel_basis(self) -> float:
        """W_net over the exergy of the fuel stream at supply conditions only."""
        return self.W_net / self.exergy_fuel

    # Plant-level residuals, independent of the component bookkeeping.
    @property
    def mass_residual(self) -> float:
        s = self.streams
        return s["air_in"].m_dot + s["fuel_in"].m_dot - s["exhaust"].m_dot

    @property
    def energy_residual(self) -> float:
        s = self.streams
        comb = self.component("combustor")
        losses = (
            comb.heat_loss
            + self.component("mechanical and generator").heat_loss
            + self.component("fuel compressor motor").heat_loss
        )
        return s["air_in"].H + s["fuel_in"].H - s["exhaust"].H - self.W_net - losses

    @property
    def exergy_residual(self) -> float:
        return (
            self.exergy_air
            + self.exergy_fuel
            - self.exergy_exhaust
            - self.W_net
            - self.total_irreversibility
        )

    def component(self, name: str) -> ComponentResult:
        for c in self.components:
            if c.name == name:
                return c
        raise KeyError(name)


def _combustor(
    air: Stream, fuel_comp: Composition, T_fuel: float, P_fuel: float, inp: GasTurbineInputs
) -> tuple[ComponentResult, Stream]:
    """Solve the fuel flow that gives TIT, return the combustor and fuel stream."""
    env = inp.env
    p3 = air.p * (1.0 - inp.dp_comb_fraction)
    lhv_mix = mixture_lhv_molar(fuel_comp)
    o2_air = air.n_dot * air.comp.get("O2")

    def build(n_f: float):
        fuel = Stream("fuel to combustor", fuel_comp, n_f, T_fuel, P_fuel)
        moles = {sp: air.n_dot * x for sp, x in zip(SPECIES, air.comp.x) if x > 0.0}
        fuel_moles = {sp: n_f * x for sp, x in zip(SPECIES, fuel_comp.x) if x > 0.0}
        products_moles = complete_combustion(fuel_moles, moles)
        # Moles are not conserved for heavier hydrocarbons (C2H6 + 3.5 O2 -> 2 CO2 + 3 H2O),
        # so the product flow is the sum of the product moles.
        dn = n_f * sum(
            x * (ATOMS[sp].get("H", 0) / 4.0 - 1.0)
            for sp, x in zip(SPECIES, fuel_comp.x)
            if x > 0.0 and sp in COMBUSTIBLE
        )  # exactly zero for pure CH4
        out = Stream("combustion products", Composition.from_moles(products_moles),
                     air.n_dot + n_f + dn, inp.TIT, p3)
        # The heat loss is a fraction of the fuel LHV (mixture basis).
        q_loss = (1.0 - inp.eta_comb) * n_f * lhv_mix
        return fuel, out, q_loss

    def residual(n_f: float) -> float:
        fuel, out, q = build(n_f)
        return air.H + fuel.H - out.H - q

    o2_per_kmol_fuel = mixture_oxygen_required(fuel_comp)
    if not o2_per_kmol_fuel > 0.0:
        raise InfeasibleCaseError("fuel has no combustible species")
    n_f_max = o2_air / o2_per_kmol_fuel  # stoichiometric limit
    lo, hi = 1e-12 * n_f_max, n_f_max * (1.0 - 1e-9)
    if residual(lo) * residual(hi) > 0.0:
        raise InfeasibleCaseError(
            "turbine inlet temperature cannot be reached within the flammability limit"
        )
    n_f = brentq(residual, lo, hi, xtol=1e-18, rtol=1e-15, maxiter=300)
    fuel, out, q = build(n_f)
    comb = ComponentResult(
        "combustor", (air, fuel), (out,), heat_loss=q, env=env, reacting=True
    )
    return comb, fuel


def solve_gas_turbine(inp: GasTurbineInputs) -> GasTurbineResult:
    """Solve the shared core for the given inputs and air flow."""
    if inp.pressure_ratio <= 1.0:
        raise InfeasibleCaseError("pressure ratio must exceed 1")
    env = inp.env
    air_in = Stream("air in", inp.air, inp.n_air, inp.inlet_temperature, inp.P_amb)
    ac = compressor("air compressor", air_in, inp.pressure_ratio * inp.P_amb, inp.eta_ac, env,
                    outlet_name="compressor outlet")
    air2 = ac.outlets[0]

    # The fuel compressor outlet state per kmol does not depend on the flow.
    unit = Stream("unit", inp.fuel, 1.0, inp.T_fuel, inp.P_fuel_in)
    t_fuel_out = compressor("probe", unit, inp.P_fuel_out, inp.eta_fc, env).outlets[0].T

    comb, fuel2 = _combustor(air2, inp.fuel, t_fuel_out, inp.P_fuel_out, inp)
    n_f = fuel2.n_dot
    fuel_in = Stream("fuel in", inp.fuel, n_f, inp.T_fuel, inp.P_fuel_in)
    fc = compressor("fuel compressor", fuel_in, inp.P_fuel_out, inp.eta_fc, env,
                    outlet_name="fuel to combustor")
    products = comb.outlets[0]
    gt = turbine("gas turbine", products, inp.p_exhaust, inp.eta_gt, env, outlet_name="exhaust")
    exhaust = gt.outlets[0]

    w_t, w_ac, w_fc = gt.work_out, ac.work_in, fc.work_in
    gen = power_conversion_loss("mechanical and generator", w_t - w_ac, inp.eta_mech_gen, env)
    motor = power_conversion_loss("fuel compressor motor", w_fc / inp.eta_motor, inp.eta_motor, env)
    w_net = gen.work_out - motor.work_in
    lhv_power = n_f * mixture_lhv_molar(inp.fuel)

    # Use the combustor's own fuel stream (same state) and the compressed stream
    # from the fuel compressor interchangeably; they share T, p and flow.
    streams = {
        "air_in": air_in,
        "air_compressed": air2,
        "fuel_in": fuel_in,
        "fuel_compressed": fc.outlets[0],
        "products": products,
        "exhaust": exhaust,
    }
    flags: list[str] = []
    if w_net <= 0.0:
        flags.append("non-positive net power")
    return GasTurbineResult(
        inputs=inp,
        streams=streams,
        components=(ac, fc, motor, comb, gt, gen),
        W_turbine=w_t,
        W_air_compressor=w_ac,
        W_fuel_compressor=w_fc,
        W_net=w_net,
        fuel_lhv_power=lhv_power,
        eta_thermal=w_net / lhv_power,
        exergy_fuel=fuel_in.ex(env),
        exergy_air=air_in.ex(env),
        exergy_exhaust=exhaust.ex(env),
        flags=tuple(flags),
    )


def air_flow_for_net_power(inp: GasTurbineInputs, target_kw: float) -> float:
    """Air flow, kmol/s, that gives the target net output at the given inputs."""
    def residual(n: float) -> float:
        return solve_gas_turbine(replace(inp, n_air=n)).W_net - target_kw

    lo, hi = 1e-3, 1e3
    if residual(lo) * residual(hi) > 0.0:
        raise InfeasibleCaseError("target net power cannot be bracketed")
    try:
        return brentq(residual, lo, hi, xtol=1e-14, rtol=1e-14, maxiter=300)
    except RuntimeError as exc:  # pragma: no cover
        raise ConvergenceError(str(exc)) from exc


def derated_air_flow(
    n_design: float, T_design: float, P_design: float, T_amb: float, P_amb: float
) -> float:
    """Air flow at off-design ambient for a constant inlet volume flow."""
    return n_design * (P_amb / T_amb) / (P_design / T_design)


def solve_at_load(inp: GasTurbineInputs, load_factor: float) -> GasTurbineResult:
    """Part load by reducing TIT, with air flow and pressure ratio fixed.

    load_factor is the fraction of the net output at the set TIT.
    """
    if not 0.0 < load_factor <= 1.0:
        raise InfeasibleCaseError("load factor must be in (0, 1]")
    rated = solve_gas_turbine(inp).W_net
    target = load_factor * rated

    def residual(tit: float) -> float:
        return solve_gas_turbine(replace(inp, TIT=tit)).W_net - target

    if load_factor >= 1.0:
        return solve_gas_turbine(inp)
    # Lowest useful TIT: just above the compressor discharge, where net work is negative.
    lo = solve_gas_turbine(inp).streams["air_compressed"].T + 1.0
    hi = inp.TIT
    if residual(lo) > 0.0:
        raise InfeasibleCaseError("load factor is below the minimum reachable by TIT reduction")
    tit = brentq(residual, lo, hi, xtol=1e-10, rtol=1e-14, maxiter=300)
    return solve_gas_turbine(replace(inp, TIT=tit))
