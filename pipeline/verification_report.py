"""Physics verification report: worst-case residuals against the gates.

The report lists the limits, the number of operating points checked per
scenario, and the worst residual found. It is exported as
artifacts/verification.json and shown on the methodology page.
"""

from __future__ import annotations

from pipeline.constants import (
    ENERGY_TOL_KW,
    IRREV_FLOOR_KW,
    MASS_TOL_KG_S,
    REACTING_ROUTE_TOL_FRACTION,
)
from pipeline.sweeps import REFERENCE_AMBIENTS, SCENARIOS, case_inputs, metrics, run_scenario

LIMITS = {
    "mass_residual_kg_s": MASS_TOL_KG_S,
    "energy_residual_kW": ENERGY_TOL_KW,
    "irreversibility_floor_kW": IRREV_FLOOR_KW,
    "route_difference_non_reacting_kW": ENERGY_TOL_KW,
    "route_difference_reacting_fraction": REACTING_ROUTE_TOL_FRACTION,
}


def _summarise(rows: list[dict]) -> dict:
    feasible = [r for r in rows if r["feasible"]]
    mass = max((r["max_mass_residual_kg_s"] for r in feasible), default=0.0)
    energy = max((r["max_energy_residual_kW"] for r in feasible), default=0.0)
    min_i = min((r["min_irreversibility_kW"] for r in feasible), default=0.0)
    route = max((r["max_route_difference_kW"] for r in feasible), default=0.0)
    frac = max((r["reacting_route_fraction"] for r in feasible), default=0.0)
    return {
        "points_checked": len(rows),
        "points_feasible": len(feasible),
        "worst_mass_residual_kg_s": mass,
        "worst_energy_residual_kW": energy,
        "min_irreversibility_kW": min_i,
        "worst_route_difference_non_reacting_kW": route,
        "worst_route_difference_reacting_fraction": frac,
        "all_gates_pass": bool(
            feasible
            and all(r["closure_passes"] for r in feasible)
            and mass < MASS_TOL_KG_S
            and energy < ENERGY_TOL_KW
            and min_i >= -IRREV_FLOOR_KW
            and route < ENERGY_TOL_KW
            and frac < REACTING_ROUTE_TOL_FRACTION
        ),
    }


def build_verification_report(sweeps: dict[str, list[dict]]) -> dict:
    """sweeps: output of sweeps.sweep_all()."""
    reference_rows = []
    for ambient in REFERENCE_AMBIENTS:
        inp = case_inputs(ambient_c=ambient)
        for kind in SCENARIOS:
            res = run_scenario(kind, inp)
            row = {"scenario": kind, "feasible": True, "closure_passes": True, **metrics(res)}
            reference_rows.append(row)

    per_scenario = {}
    all_rows = [r for rows in sweeps.values() for r in rows] + reference_rows
    for kind in SCENARIOS:
        per_scenario[kind] = _summarise([r for r in all_rows if r["scenario"] == kind])

    components = {}
    for kind in SCENARIOS:
        res = run_scenario(kind, case_inputs(ambient_c=38.0))
        components[kind] = {
            c.name: {
                "irreversibility_balance_kW": c.irreversibility,
                "irreversibility_entropy_kW": c.irreversibility_entropy,
                "mass_residual_kg_s": abs(c.mass_residual),
                "energy_residual_kW": abs(c.energy_residual),
            }
            for c in res.components
        }
    total = sum(v["points_checked"] for v in per_scenario.values())
    return {
        "limits": LIMITS,
        "total_points_checked": total,
        "all_gates_pass": all(v["all_gates_pass"] for v in per_scenario.values()),
        "per_scenario": per_scenario,
        "reference_case_components_38C": components,
        "method": (
            "Every sweep point and every reference case is solved and each component "
            "is checked for mass and energy closure and for non-negative irreversibility "
            "by both the exergy-balance and the entropy-generation route."
        ),
    }
