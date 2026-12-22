"""Moist air composition from temperature, pressure and relative humidity."""

from __future__ import annotations

from pipeline.errors import InfeasibleCaseError
from pipeline.fluids import Composition
from pipeline.steam import saturation_pressure, saturation_temperature, triple_point_pressure

# Water vapour fraction is kept just below saturation so the real-vapour
# branch of the property model applies at a saturated state.
SATURATION_MARGIN = 1.0e-9

# Water fractions below this are treated as dry air (relative humidity below about 3e-8).
MIN_VAPOUR_FRACTION = 1.0e-9


def moist_air(T: float, P: float, relative_humidity: float) -> Composition:
    """Moist air with 79/21 N2/O2 dry basis. relative_humidity in [0, 1]."""
    if not 0.0 <= relative_humidity <= 1.0:
        raise InfeasibleCaseError("relative humidity must be in [0, 1]")
    y = relative_humidity * saturation_pressure(T) / P
    if y < MIN_VAPOUR_FRACTION:
        y = 0.0  # CoolProp cannot evaluate vanishing partial pressures
    if y >= 1.0:
        raise InfeasibleCaseError("water vapour pressure exceeds total pressure")
    return Composition.from_moles({"N2": 0.79 * (1.0 - y), "O2": 0.21 * (1.0 - y), "H2O": y})


def saturated_vapour_fraction(T: float, P: float) -> float:
    """Mole fraction of water in air saturated at T and P, just below saturation."""
    return saturation_pressure(T) / P * (1.0 - SATURATION_MARGIN)


def dew_point(T: float, P: float, relative_humidity: float) -> float | None:
    """Dew-point temperature, K.

    None for completely dry air, and None when the vapour partial pressure is
    below the triple-point pressure of water: the vapour would then deposit as
    frost, so there is no liquid dew point, and the liquid-vapour saturation
    line is not defined there.
    """
    if relative_humidity <= 0.0:
        return None
    pv = relative_humidity * saturation_pressure(T)
    if pv < triple_point_pressure():
        return None
    return saturation_temperature(pv)
