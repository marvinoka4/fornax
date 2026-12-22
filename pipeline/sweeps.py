"""One-at-a-time parametric sweeps for every scenario.

Base case: the Canaanland machine (pressure ratio 10.2, TIT 1,050 C) at 30 C
ambient with 65 % relative humidity, constant inlet volume flow (air flow set
by the calibration), and the IAC sub-case cooling the intake to 15 C. Each
sweep varies one of ambient temperature, pressure ratio or TIT.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Callable

from pipeline.calibration import canaanland_inputs, w_net_target_kw
from pipeline.errors import ConvergenceError, InfeasibleCaseError
from pipeline.gasturbine import GasTurbineInputs, air_flow_for_net_power, derated_air_flow
from pipeline.humid import moist_air
from pipeline.scenarios import PlantResult, SteamCycleParams, ccgt, cchp, ocgt

SCENARIOS = ("OCGT", "CCGT", "CCHP", "CCHP+IAC")
RELATIVE_HUMIDITY = 0.65  # assumption, typical Ogun State dry-season ambient (owner)

AMBIENT_GRID_C = tuple(float(v) for v in range(20, 43, 2))
PRESSURE_RATIO_GRID = tuple(float(v) for v in range(6, 19))
TIT_GRID_C = tuple(float(v) for v in range(950, 1201, 25))

BASE_AMBIENT_C = 30.0
REFERENCE_AMBIENTS = (30.0, 38.0)

_CAL = canaanland_inputs()
_N_DESIGN = air_flow_for_net_power(_CAL, w_net_target_kw())
_P0 = _CAL.P_amb
_T_DESIGN = _CAL.T_amb


def design_air_flow() -> float:
    """Air flow of the calibrated machine, kmol/s."""
    return _N_DESIGN


def case_inputs(
    ambient_c: float = BASE_AMBIENT_C,
    pressure_ratio: float | None = None,
    tit_c: float | None = None,
    relative_humidity: float = RELATIVE_HUMIDITY,
) -> GasTurbineInputs:
    """Inputs for one operating point with ambient derating applied."""
    base = canaanland_inputs(_N_DESIGN)
    T = ambient_c + 273.15
    return replace(
        base,
        T_amb=T,
        n_air=derated_air_flow(_N_DESIGN, _T_DESIGN, _P0, T, _P0),
        air=moist_air(T, _P0, relative_humidity),
        pressure_ratio=base.pressure_ratio if pressure_ratio is None else pressure_ratio,
        TIT=base.TIT if tit_c is None else tit_c + 273.15,
    )


def run_scenario(
    kind: str, inp: GasTurbineInputs, steam: SteamCycleParams | None = None
) -> PlantResult:
    steam = steam or SteamCycleParams()
    if kind == "OCGT":
        return ocgt(inp)
    if kind == "CCGT":
        return ccgt(inp, steam)
    if kind == "CCHP":
        return cchp(inp, iac=False)
    if kind == "CCHP+IAC":
        return cchp(inp, iac=True)
    raise ValueError(f"unknown scenario {kind!r}")


def metrics(result: PlantResult) -> dict:
    """Flat numeric summary of a plant result."""
    x = result.extras
    return {
        "W_net_kW": result.W_net,
        "W_gas_turbine_kW": result.core.W_net,
        "W_steam_kW": x.get("W_steam_turbine_net_kW", 0.0),
        "Q_cool_useful_kW": result.Q_cool_useful,
        "fuel_lhv_kW": result.fuel_lhv_power,
        "eta_thermal_percent": 100.0 * result.eta_thermal,
        "eta_exergy_percent": 100.0 * result.eta_exergy,
        "euf_percent": 100.0 * result.energy_utilisation_factor,
        "T_exhaust_C": x["T_exhaust_C"],
        "stack_T_C": x.get("stack_T_C", x["T_exhaust_C"]),
        "air_flow_kg_s": result.core.streams["air_in"].m_dot,
        "max_mass_residual_kg_s": max(abs(result.closure.max_mass_residual), abs(result.mass_residual)),
        "max_energy_residual_kW": max(abs(result.closure.max_energy_residual), abs(result.energy_residual)),
        "min_irreversibility_kW": min(
            result.closure.min_irreversibility, result.closure.min_irreversibility_entropy
        ),
        "max_route_difference_kW": result.closure.max_route_difference,
        "reacting_route_fraction": result.closure.max_reacting_route_fraction,
        "closure_passes": bool(
            result.closure.passes
            and abs(result.mass_residual) < 1e-9
            and abs(result.energy_residual) < 1e-6
        ),
    }


_VARIABLES: dict[str, Callable[[float], dict]] = {
    "ambient_C": lambda v: {"ambient_c": v},
    "pressure_ratio": lambda v: {"pressure_ratio": v},
    "tit_C": lambda v: {"tit_c": v},
}


def sweep(
    variable: str,
    values: tuple[float, ...],
    scenarios: tuple[str, ...] = SCENARIOS,
    steam: SteamCycleParams | None = None,
) -> list[dict]:
    """Rows for one variable over its grid for each scenario.

    Infeasible points are kept as rows with feasible False and the reason in
    flags; they are never dropped.
    """
    rows = []
    for kind in scenarios:
        for v in values:
            kwargs = _VARIABLES[variable](v)
            row = {"scenario": kind, "variable": variable, "value": v}
            ambient = kwargs.get("ambient_c", BASE_AMBIENT_C)
            try:
                inp = case_inputs(**kwargs)
                res = run_scenario(kind, inp, steam)
                row.update(
                    ambient_C=ambient,
                    pressure_ratio=inp.pressure_ratio,
                    tit_C=inp.TIT - 273.15,
                )
                row.update(metrics(res))
                row["feasible"] = True
                row["flags"] = "; ".join(res.flags)
            except (InfeasibleCaseError, ConvergenceError, ValueError) as exc:
                row.update(feasible=False, flags=f"infeasible: {exc}")
            rows.append(row)
    return rows


def sweep_all(steam: SteamCycleParams | None = None) -> dict[str, list[dict]]:
    return {
        "ambient_C": sweep("ambient_C", AMBIENT_GRID_C, steam=steam),
        "pressure_ratio": sweep("pressure_ratio", PRESSURE_RATIO_GRID, steam=steam),
        "tit_C": sweep("tit_C", TIT_GRID_C, steam=steam),
    }


ROW_COLUMNS = (
    "scenario",
    "variable",
    "value",
    "ambient_C",
    "pressure_ratio",
    "tit_C",
    "W_net_kW",
    "W_gas_turbine_kW",
    "W_steam_kW",
    "Q_cool_useful_kW",
    "fuel_lhv_kW",
    "eta_thermal_percent",
    "eta_exergy_percent",
    "euf_percent",
    "T_exhaust_C",
    "stack_T_C",
    "air_flow_kg_s",
    "max_mass_residual_kg_s",
    "max_energy_residual_kW",
    "min_irreversibility_kW",
    "max_route_difference_kW",
    "reacting_route_fraction",
    "closure_passes",
    "feasible",
    "flags",
)
