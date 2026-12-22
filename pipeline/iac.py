"""Compressor inlet air cooling (IAC) coil with condensate.

Humid air is cooled at constant pressure to the target temperature and leaves
saturated. When the target is below the dew point, water condenses and leaves
as liquid at the target temperature, which must be drained. The heat removed,
sensible plus latent, is delivered to the chilled-water loop at its entropic
mean temperature.
"""

from __future__ import annotations

from dataclasses import dataclass

from pipeline.components import ComponentResult, Stream
from pipeline.errors import InfeasibleCaseError
from pipeline.exergy import DEFAULT_ENV, Environment
from pipeline.fluids import Composition
from pipeline.humid import saturated_vapour_fraction
from pipeline.steam import WaterStream


@dataclass(frozen=True)
class IACResult:
    component: ComponentResult
    air_out: Stream
    condensate: WaterStream | None
    heat_removed: float  # kW
    sensible_kW: float
    latent_kW: float
    condensing: bool


def water_fraction(comp: Composition) -> float:
    return comp.get("H2O")


def cooled_air_composition(T_target: float, P: float, y_in: float) -> tuple[Composition, bool]:
    """Composition leaving the coil and whether water condenses."""
    y_sat = saturated_vapour_fraction(T_target, P)
    if y_in <= y_sat:
        return None, False  # type: ignore[return-value]
    return Composition.from_moles(
        {"N2": 0.79 * (1.0 - y_sat), "O2": 0.21 * (1.0 - y_sat), "H2O": y_sat}
    ), True


def inlet_air_cooler(
    name: str,
    air_out_flow: float,
    air_in_comp: Composition,
    T_in: float,
    T_target: float,
    P: float,
    T_chilled_mean: float,
    env: Environment = DEFAULT_ENV,
) -> IACResult:
    """Cool humid air from T_in to T_target.

    air_out_flow is the molar flow leaving the coil (the flow the compressor
    takes). The entering flow follows from the dry-air balance.
    """
    if not T_target < T_in:
        raise InfeasibleCaseError("IAC target must be below the ambient temperature")
    if not T_target > T_chilled_mean:
        raise InfeasibleCaseError("IAC target must exceed the chilled-water temperature")
    y_in = air_in_comp.get("H2O")
    out_comp, condensing = cooled_air_composition(T_target, P, y_in)
    if not condensing:
        out_comp = air_in_comp
        n_in = air_out_flow
        condensate = None
    else:
        y_out = out_comp.get("H2O")
        n_dry = air_out_flow * (1.0 - y_out)
        n_in = n_dry / (1.0 - y_in)
        n_cond = n_in - air_out_flow
        condensate = WaterStream.from_pT("condensate", n_cond, P, T_target)
    air_in = Stream("ambient air", air_in_comp, n_in, T_in, P)
    air_out = Stream("cooled air", out_comp, air_out_flow, T_target, P)
    outlets = (air_out,) if condensate is None else (air_out, condensate)
    q = air_in.H - air_out.H - (condensate.H if condensate else 0.0)
    if q <= 0.0:
        raise InfeasibleCaseError("no heat removed by the IAC coil")
    comp = ComponentResult(
        name, (air_in,), outlets, heat_out=q, heat_out_T=T_chilled_mean, env=env
    )
    # Split of the duty: latent is the enthalpy of the condensed water at the
    # inlet state relative to liquid at the target; the rest is sensible.
    latent = 0.0
    if condensate is not None:
        vapour_in = WaterStream.from_pT("v", condensate.n_dot, P * y_in, T_in)
        latent = vapour_in.H - condensate.H
    return IACResult(comp, air_out, condensate, q, q - latent, latent, condensing)
