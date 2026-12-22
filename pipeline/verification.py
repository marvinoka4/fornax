"""Closure checks shared by tests and the exported verification artefact."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from pipeline.components import ComponentResult
from pipeline.constants import (
    ENERGY_TOL_KW,
    IRREV_FLOOR_KW,
    MASS_TOL_KG_S,
    REACTING_ROUTE_TOL_FRACTION,
)


@dataclass(frozen=True)
class ClosureReport:
    """Worst-case residuals over a set of components."""

    max_mass_residual: float  # kg/s
    max_energy_residual: float  # kW
    min_irreversibility: float  # kW, exergy-balance route
    min_irreversibility_entropy: float  # kW, T0 S_gen route
    max_route_difference: float  # kW, non-reacting components
    max_reacting_route_fraction: float  # of exergy supplied
    components: int

    @property
    def passes(self) -> bool:
        return (
            self.max_mass_residual < MASS_TOL_KG_S
            and self.max_energy_residual < ENERGY_TOL_KW
            and self.min_irreversibility >= -IRREV_FLOOR_KW
            and self.min_irreversibility_entropy >= -IRREV_FLOOR_KW
            and self.max_route_difference < ENERGY_TOL_KW
            and self.max_reacting_route_fraction < REACTING_ROUTE_TOL_FRACTION
        )

    def failures(self) -> list[str]:
        out = []
        if not self.max_mass_residual < MASS_TOL_KG_S:
            out.append(f"mass residual {self.max_mass_residual:.3e} kg/s")
        if not self.max_energy_residual < ENERGY_TOL_KW:
            out.append(f"energy residual {self.max_energy_residual:.3e} kW")
        if not self.min_irreversibility >= -IRREV_FLOOR_KW:
            out.append(f"negative I_k (balance) {self.min_irreversibility:.3e} kW")
        if not self.min_irreversibility_entropy >= -IRREV_FLOOR_KW:
            out.append(f"negative I_k (entropy) {self.min_irreversibility_entropy:.3e} kW")
        if not self.max_route_difference < ENERGY_TOL_KW:
            out.append(f"route difference {self.max_route_difference:.3e} kW")
        if not self.max_reacting_route_fraction < REACTING_ROUTE_TOL_FRACTION:
            out.append(f"reacting route fraction {self.max_reacting_route_fraction:.3e}")
        return out


def closure_report(components: Iterable[ComponentResult]) -> ClosureReport:
    comps = list(components)
    reacting = [c for c in comps if c.reacting]
    plain = [c for c in comps if not c.reacting]
    return ClosureReport(
        max_mass_residual=max(abs(c.mass_residual) for c in comps),
        max_energy_residual=max(abs(c.energy_residual) for c in comps),
        min_irreversibility=min(c.irreversibility for c in comps),
        min_irreversibility_entropy=min(c.irreversibility_entropy for c in comps),
        max_route_difference=max((abs(c.route_difference) for c in plain), default=0.0),
        max_reacting_route_fraction=max(
            (abs(c.route_difference) / c.exergy_in for c in reacting), default=0.0
        ),
        components=len(comps),
    )
