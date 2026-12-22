"""Single-pressure heat recovery steam generator with a pinch-point solver.

Sections along the gas path: superheater, evaporator, economiser. The steam
flow is the root (SciPy brentq) of

    T_gas(evaporator outlet) - T_sat = pinch.

If the resulting stack temperature falls below the minimum, the steam flow is
reduced until the stack sits at the minimum, the pinch then exceeds its set
value, and the case is flagged.
"""

from __future__ import annotations

from dataclasses import dataclass

from scipy.optimize import brentq

from pipeline.components import ComponentResult, Stream
from pipeline.errors import InfeasibleCaseError
from pipeline.exergy import DEFAULT_ENV, Environment
from pipeline.fluids import mixture_h, temperature_from_h
from pipeline.steam import WaterStream, saturation_temperature


@dataclass(frozen=True)
class HRSGParams:
    p_steam: float = 30.0e5  # Pa (30 bar)
    pinch: float = 15.0  # K
    superheater_approach: float = 25.0  # K, gas inlet minus steam outlet (assumption)
    stack_min: float = 130.0 + 273.15  # K
    dp_gas_fraction: float = 0.0  # gas-side pressure drop (assumption: none)


@dataclass(frozen=True)
class HRSGSolution:
    component: ComponentResult
    steam: WaterStream
    pinch_actual: float  # K
    stack_clamped: bool
    sections_kW: dict[str, float]
    T_sat: float
    flags: tuple[str, ...]


def solve_hrsg(
    gas: Stream,
    feedwater: WaterStream,
    params: HRSGParams = HRSGParams(),
    env: Environment = DEFAULT_ENV,
) -> HRSGSolution:
    """Solve the HRSG for the steam flow. feedwater supplies the state, not the flow."""
    p_gas_out = gas.p * (1.0 - params.dp_gas_fraction)
    t_sat = saturation_temperature(params.p_steam)
    t_steam = gas.T - params.superheater_approach
    if t_steam <= t_sat + 1.0:
        raise InfeasibleCaseError("exhaust too cold for a superheated 30 bar steam cycle")
    sat_liq = WaterStream.from_px("sat liquid", 1.0, params.p_steam, 0.0)
    steam1 = WaterStream.from_pT("steam", 1.0, params.p_steam, t_steam)
    q_per_kmol_evap_sh = steam1.h_molar - sat_liq.h_molar
    q_per_kmol_total = steam1.h_molar - feedwater.h_molar

    n_g = gas.n_dot
    h_in = gas.h_molar

    def t_gas_after_evaporator(n_s: float) -> float:
        h = h_in - n_s * q_per_kmol_evap_sh / n_g
        return temperature_from_h(gas.comp, p_gas_out, h)

    def pinch_residual(n_s: float) -> float:
        return t_gas_after_evaporator(n_s) - (t_sat + params.pinch)

    h_pinch = mixture_h(gas.comp, t_sat + params.pinch, p_gas_out)
    n_s_est = n_g * (h_in - h_pinch) / q_per_kmol_evap_sh
    if n_s_est <= 0.0:
        raise InfeasibleCaseError("gas inlet is below the pinch temperature")
    n_s = brentq(pinch_residual, 1e-6 * n_s_est, 1.2 * n_s_est, xtol=1e-16, rtol=1e-14, maxiter=200)

    def stack_for(n: float, t_g2: float) -> float:
        h2 = mixture_h(gas.comp, t_g2, p_gas_out)
        h_st = h2 - n * (sat_liq.h_molar - feedwater.h_molar) / n_g
        return temperature_from_h(gas.comp, p_gas_out, h_st)

    t_stack = stack_for(n_s, t_sat + params.pinch)
    clamped = False
    flags: list[str] = []
    if t_stack < params.stack_min:
        clamped = True
        h_min = mixture_h(gas.comp, params.stack_min, p_gas_out)
        n_s = n_g * (h_in - h_min) / q_per_kmol_total
        t_stack = params.stack_min
        flags.append("stack temperature clamped at minimum; pinch exceeds its set value")

    t_g2 = t_gas_after_evaporator(n_s)
    pinch_actual = t_g2 - t_sat
    steam = steam1.with_flow("steam", n_s)
    fw = feedwater.with_flow(feedwater.name, n_s)
    gas_out = Stream("stack gas", gas.comp, n_g, t_stack, p_gas_out)
    comp = ComponentResult("HRSG", (gas, fw), (gas_out, steam), env=env)

    sat_vap = WaterStream.from_px("sat vapour", 1.0, params.p_steam, 1.0)
    sections = {
        "superheater": n_s * (steam1.h_molar - sat_vap.h_molar),
        "evaporator": n_s * (sat_vap.h_molar - sat_liq.h_molar),
        "economiser": n_s * (sat_liq.h_molar - feedwater.h_molar),
    }
    return HRSGSolution(
        component=comp,
        steam=steam,
        pinch_actual=pinch_actual,
        stack_clamped=clamped,
        sections_kW=sections,
        T_sat=t_sat,
        flags=tuple(flags),
    )
