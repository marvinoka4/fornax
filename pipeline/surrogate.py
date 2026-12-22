"""Precomputed grid for the browser model, with measured interpolation error.

The web client cannot run CoolProp, so it interpolates a rectilinear grid of
engine results (multilinear). The grid axes are ambient temperature, pressure
ratio, rated TIT and load factor. Load factor sets the actual TIT through the
gas-turbine part-load law (assumption part_load_by_tit) evaluated for the
plain gas turbine at the same ambient; the same TIT is then used by every
scenario.

Error is the maximum relative difference between the interpolation and a
full engine solve at points that are not grid nodes. Axes are refined until
the error on an independent test set is within the limit.
"""

from __future__ import annotations

import itertools
import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import numpy as np

from pipeline.calibration import load_raw
from pipeline.errors import InfeasibleCaseError
from pipeline.export import fmt_float
from pipeline.gasturbine import solve_at_load
from pipeline.sweeps import SCENARIOS, case_inputs, metrics, run_scenario

AXIS_NAMES = ("ambient_C", "pressure_ratio", "tit_C", "load_factor")
BOUNDS = {
    "ambient_C": (20.0, 42.0),
    "pressure_ratio": (6.0, 18.0),
    "tit_C": (950.0, 1200.0),
    "load_factor": (0.5, 1.0),
}
STORED_METRICS = (
    "W_net_kW",
    "eta_thermal_percent",
    "eta_exergy_percent",
    "fuel_lhv_kW",
    "Q_cool_useful_kW",
)
ERROR_METRICS = ("W_net_kW", "eta_thermal_percent", "eta_exergy_percent")
ERROR_LIMIT_PERCENT = 0.5

AXES_FILE = Path(__file__).parent / "data" / "surrogate_axes.json"
TUNE_SEED = 20260101
TEST_SEED = 20260202
TUNE_POINTS = 80
TEST_POINTS = 200
INITIAL_AXES = {
    "ambient_C": [20.0, 31.0, 42.0],
    "pressure_ratio": [6.0, 12.0, 18.0],
    "tit_C": [950.0, 1075.0, 1200.0],
    "load_factor": [0.5, 0.75, 1.0],
}


def load_axes() -> dict[str, list[float]]:
    return json.loads(AXES_FILE.read_text(encoding="utf-8"))["axes"]


@lru_cache(maxsize=None)
def evaluate_point(point: tuple[float, float, float, float]) -> dict:
    """Engine results of every scenario at (ambient C, PR, TIT C, load factor)."""
    amb, pr, tit, load = point
    inp = case_inputs(amb, pr, tit)
    if load < 1.0:
        core = solve_at_load(inp, load)
        inp = replace(inp, TIT=core.inputs.TIT)
    out = {}
    for kind in SCENARIOS:
        m = metrics(run_scenario(kind, inp))
        if not m["closure_passes"]:
            raise InfeasibleCaseError(f"closure failed at {point} for {kind}")
        out[kind] = {k: m[k] for k in STORED_METRICS}
    return out


def build_grid(axes: dict[str, list[float]]) -> dict:
    """values[kind][metric] is a flat list in C order over AXIS_NAMES."""
    values = {k: {m: [] for m in STORED_METRICS} for k in SCENARIOS}
    for point in itertools.product(*(axes[n] for n in AXIS_NAMES)):
        res = evaluate_point(tuple(float(v) for v in point))
        for k in SCENARIOS:
            for m in STORED_METRICS:
                values[k][m].append(fmt_float(res[k][m]))
    return values


def interpolate(axes: dict[str, list[float]], flat: list[float], point: tuple[float, ...]) -> float:
    """Multilinear interpolation on a rectilinear grid (C-ordered flat values)."""
    grids = [axes[n] for n in AXIS_NAMES]
    shape = [len(g) for g in grids]
    idx, frac = [], []
    for g, x in zip(grids, point):
        x = min(max(x, g[0]), g[-1])
        j = int(np.searchsorted(g, x, side="right")) - 1
        j = min(max(j, 0), len(g) - 2)
        idx.append(j)
        frac.append((x - g[j]) / (g[j + 1] - g[j]))
    total = 0.0
    for corner in itertools.product((0, 1), repeat=len(grids)):
        w = 1.0
        flat_index = 0
        for d, c in enumerate(corner):
            w *= frac[d] if c else 1.0 - frac[d]
            flat_index = flat_index * shape[d] + idx[d] + c
        if w != 0.0:
            total += w * flat[flat_index]
    return total


def random_points(n: int, seed: int) -> list[tuple[float, float, float, float]]:
    rng = np.random.default_rng(seed)
    lo = np.array([BOUNDS[a][0] for a in AXIS_NAMES])
    hi = np.array([BOUNDS[a][1] for a in AXIS_NAMES])
    pts = lo + rng.random((n, len(AXIS_NAMES))) * (hi - lo)
    return [tuple(float(fmt_float(v)) for v in row) for row in pts]


def error_report(axes: dict, values: dict, points: list[tuple]) -> dict:
    """Maximum relative error in percent per scenario and metric."""
    report = {k: {m: 0.0 for m in ERROR_METRICS} for k in SCENARIOS}
    worst = {"percent": 0.0}
    for p in points:
        truth = evaluate_point(p)
        for k in SCENARIOS:
            for m in ERROR_METRICS:
                approx = interpolate(axes, values[k][m], p)
                err = 100.0 * abs(approx - truth[k][m]) / abs(truth[k][m])
                if err > report[k][m]:
                    report[k][m] = err
                if err > worst["percent"]:
                    worst = {"percent": err, "scenario": k, "metric": m, "point": list(p)}
    return {"per_scenario": report, "max_percent": worst["percent"], "worst_case": worst}


def refine(target_percent: float = 0.4, max_nodes: int = 6000) -> dict[str, list[float]]:
    """Greedy bisection of the axis that buys the most error reduction per node."""
    axes = {k: list(v) for k, v in INITIAL_AXES.items()}
    tune = random_points(TUNE_POINTS, TUNE_SEED)

    def err_of(a: dict) -> float:
        return error_report(a, build_grid(a), tune)["max_percent"]

    def nodes(a: dict) -> int:
        return int(np.prod([len(a[n]) for n in AXIS_NAMES]))

    current = err_of(axes)
    while current > target_percent:
        best = None
        for name in AXIS_NAMES:
            cand = {k: list(v) for k, v in axes.items()}
            g = cand[name]
            cand[name] = sorted(set(g + [fmt_float(0.5 * (a + b)) for a, b in zip(g[:-1], g[1:])]))
            if nodes(cand) > max_nodes:
                continue
            e = err_of(cand)
            score = (current - e) / (nodes(cand) - nodes(axes))
            if best is None or score > best[0]:
                best = (score, name, cand, e)
        if best is None:
            raise RuntimeError("node budget exhausted before reaching the error target")
        _, name, axes, current = best
        print(f"refined {name}: {nodes(axes)} nodes, tune error {current:.4f} %", flush=True)
    return axes


def base_point() -> dict[str, float]:
    """Calibration operating point, used as the simulator's starting position."""
    raw = load_raw()
    return {
        "ambient_C": raw["ambient"]["T0_C"]["value"],
        "pressure_ratio": raw["gas_turbine"]["pressure_ratio"]["value"],
        "tit_C": raw["gas_turbine"]["TIT_C"]["value"],
        "load_factor": 1.0,
    }


def build_surrogate(axes: dict[str, list[float]] | None = None) -> dict:
    axes = axes or load_axes()
    values = build_grid(axes)
    test_points = random_points(TEST_POINTS, TEST_SEED)
    err = error_report(axes, values, test_points)
    refs = random_points(8, 7)
    reference_points = []
    for p in refs:
        truth = evaluate_point(p)
        reference_points.append(
            {
                "point": list(p),
                "engine": {k: {m: truth[k][m] for m in STORED_METRICS} for k in SCENARIOS},
                "interpolated": {
                    k: {m: interpolate(axes, values[k][m], p) for m in STORED_METRICS} for k in SCENARIOS
                },
            }
        )
    return {
        "description": (
            "Rectilinear grid of engine results for browser interpolation. "
            "Values are flat lists in C order over the axes in the order given by axis_order."
        ),
        "axis_order": list(AXIS_NAMES),
        "axes": axes,
        "metrics": list(STORED_METRICS),
        "scenarios": values,
        "relative_humidity": 0.65,
        "base_point": base_point(),
        "error": {
            "limit_percent": ERROR_LIMIT_PERCENT,
            "metrics_checked": list(ERROR_METRICS),
            "test_points": TEST_POINTS,
            "test_seed": TEST_SEED,
            "method": "maximum relative difference between multilinear interpolation and a full engine solve at random points that are not grid nodes",
            "max_percent": err["max_percent"],
            "per_scenario_percent": err["per_scenario"],
            "worst_case": err["worst_case"],
            "passes": err["max_percent"] <= ERROR_LIMIT_PERCENT,
        },
        "reference_points": reference_points,
    }


if __name__ == "__main__":  # pragma: no cover
    import sys

    if "--refine" in sys.argv:
        final = refine()
        AXES_FILE.write_text(
            json.dumps({"axes": final, "note": "Generated by python -m pipeline.surrogate --refine"},
                       indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print("axes written")
    else:
        s = build_surrogate()
        print(f"max error {s['error']['max_percent']:.4f} %, passes {s['error']['passes']}")
