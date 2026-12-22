"""Steam Rankine bottoming cycle components: pump, steam turbine, condenser.

The condenser rejects its heat to the environment at T0, so the whole exergy
decrease across it is counted as destruction (assumption
condenser_heat_to_ambient).
"""

from __future__ import annotations

from pipeline.components import ComponentResult
from pipeline.exergy import DEFAULT_ENV, Environment
from pipeline.steam import WaterStream


def pump(
    name: str,
    inlet: WaterStream,
    p_out: float,
    eta_is: float,
    env: Environment = DEFAULT_ENV,
    outlet_name: str | None = None,
) -> ComponentResult:
    if not p_out > inlet.p:
        raise ValueError("pump outlet pressure must exceed inlet pressure")
    ideal = WaterStream.from_ps("ideal", inlet.n_dot, p_out, inlet.s_molar)
    h_out = inlet.h_molar + (ideal.h_molar - inlet.h_molar) / eta_is
    out = WaterStream.from_ph(outlet_name or f"{name} outlet", inlet.n_dot, p_out, h_out)
    work = inlet.n_dot * (h_out - inlet.h_molar)
    return ComponentResult(name, (inlet,), (out,), work_in=work, env=env)


def steam_turbine(
    name: str,
    inlet: WaterStream,
    p_out: float,
    eta_is: float,
    env: Environment = DEFAULT_ENV,
    outlet_name: str | None = None,
) -> ComponentResult:
    if not p_out < inlet.p:
        raise ValueError("turbine outlet pressure must be below inlet pressure")
    ideal = WaterStream.from_ps("ideal", inlet.n_dot, p_out, inlet.s_molar)
    h_out = inlet.h_molar - eta_is * (inlet.h_molar - ideal.h_molar)
    out = WaterStream.from_ph(outlet_name or f"{name} outlet", inlet.n_dot, p_out, h_out)
    work = inlet.n_dot * (inlet.h_molar - h_out)
    return ComponentResult(name, (inlet,), (out,), work_out=work, env=env)


def condenser(
    name: str,
    inlet: WaterStream,
    env: Environment = DEFAULT_ENV,
    outlet_name: str | None = None,
) -> ComponentResult:
    """Condense to saturated liquid at the inlet pressure."""
    out = WaterStream.from_px(outlet_name or f"{name} outlet", inlet.n_dot, inlet.p, 0.0)
    return ComponentResult(name, (inlet,), (out,), heat_loss=inlet.H - out.H, env=env)
