"""Exhaust-fired double-effect LiBr-H2O absorption chiller.

Black-box model with a fixed COP (supplied, 1.15). The driving heat is the
enthalpy released as the exhaust cools to the stack temperature. The chiller
absorbs COP times that heat from the chilled-water loop and rejects the sum
to ambient at T0.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from pipeline.components import ComponentResult, Stream
from pipeline.errors import InfeasibleCaseError
from pipeline.exergy import DEFAULT_ENV, Environment


def entropic_mean_temperature(t_supply: float, t_return: float) -> float:
    """Entropic mean of a sensible stream between two temperatures, K."""
    return (t_return - t_supply) / math.log(t_return / t_supply)


@dataclass(frozen=True)
class ChillerResult:
    component: ComponentResult
    stack: Stream
    driving_heat: float  # kW
    cooling_duty: float  # kW absorbed from the chilled-water loop
    heat_rejected: float  # kW to ambient


def absorption_chiller(
    name: str,
    hot_in: Stream,
    T_stack: float,
    cop: float,
    T_chilled_mean: float,
    env: Environment = DEFAULT_ENV,
) -> ChillerResult:
    if not hot_in.T > T_stack:
        raise InfeasibleCaseError("exhaust is not hotter than the stack temperature")
    out = Stream("stack gas", hot_in.comp, hot_in.n_dot, T_stack, hot_in.p)
    q_drive = hot_in.H - out.H
    q_cool = cop * q_drive
    comp = ComponentResult(
        name,
        (hot_in,),
        (out,),
        heat_in=q_cool,
        heat_in_T=T_chilled_mean,
        heat_loss=q_drive + q_cool,
        env=env,
    )
    return ChillerResult(comp, out, q_drive, q_cool, q_drive + q_cool)
