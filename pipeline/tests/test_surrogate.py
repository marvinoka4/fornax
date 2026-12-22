"""Browser surrogate: grid integrity, interpolation, measured error."""

import json

import pytest

from pipeline.calibration import REPO_ROOT
from pipeline.surrogate import (
    AXIS_NAMES,
    BOUNDS,
    ERROR_LIMIT_PERCENT,
    ERROR_METRICS,
    evaluate_point,
    interpolate,
    load_axes,
    random_points,
)
from pipeline.sweeps import SCENARIOS

GRID_PATH = REPO_ROOT / "artifacts" / "surrogate_grid.json"


def test_axes_cover_the_required_ranges_and_increase():
    axes = load_axes()
    for name in AXIS_NAMES:
        g = axes[name]
        assert (g[0], g[-1]) == BOUNDS[name]
        assert all(b > a for a, b in zip(g[:-1], g[1:]))
    assert BOUNDS["ambient_C"] == (20.0, 42.0)
    assert BOUNDS["pressure_ratio"] == (6.0, 18.0)
    assert BOUNDS["tit_C"] == (950.0, 1200.0)


def test_interpolation_reproduces_a_linear_function_exactly():
    axes = {"ambient_C": [0.0, 1.0, 3.0], "pressure_ratio": [0.0, 2.0], "tit_C": [0.0, 1.0, 2.0], "load_factor": [0.0, 1.0]}
    f = lambda a, b, c, d: 1.0 + 2.0 * a - 3.0 * b + 0.5 * c + 4.0 * d
    import itertools

    flat = [f(*p) for p in itertools.product(*(axes[n] for n in AXIS_NAMES))]
    for p in [(0.4, 1.3, 1.7, 0.2), (2.9, 0.1, 0.0, 1.0), (1.0, 2.0, 2.0, 0.0)]:
        assert interpolate(axes, flat, p) == pytest.approx(f(*p), abs=1e-12)


def test_interpolation_clamps_outside_the_grid():
    axes = {n: [0.0, 1.0] for n in AXIS_NAMES}
    flat = [float(i) for i in range(16)]
    assert interpolate(axes, flat, (-5, -5, -5, -5)) == flat[0]
    assert interpolate(axes, flat, (9, 9, 9, 9)) == flat[-1]


@pytest.fixture(scope="module")
def grid():
    if not GRID_PATH.exists():
        pytest.skip("run python -m pipeline.run first")
    return json.loads(GRID_PATH.read_text())


def test_grid_shape_and_scenarios(grid):
    n = 1
    for name in AXIS_NAMES:
        n *= len(grid["axes"][name])
    assert grid["axes"] == load_axes()
    assert set(grid["scenarios"]) == set(SCENARIOS)
    for kind in SCENARIOS:
        for m in grid["metrics"]:
            assert len(grid["scenarios"][kind][m]) == n


def test_reported_error_is_within_the_limit(grid):
    e = grid["error"]
    assert e["limit_percent"] == ERROR_LIMIT_PERCENT == 0.5
    assert e["max_percent"] <= 0.5 and e["passes"] is True
    assert e["test_points"] == 200
    assert set(e["metrics_checked"]) == set(ERROR_METRICS)


def test_error_holds_at_fresh_points_not_used_in_the_report(grid):
    pts = random_points(12, seed=424242)
    worst = 0.0
    for p in pts:
        truth = evaluate_point(p)
        for kind in SCENARIOS:
            for m in ERROR_METRICS:
                approx = interpolate(grid["axes"], grid["scenarios"][kind][m], p)
                worst = max(worst, 100.0 * abs(approx - truth[kind][m]) / abs(truth[kind][m]))
    assert worst <= ERROR_LIMIT_PERCENT


def test_grid_nodes_equal_engine_solves(grid):
    import itertools

    axes = grid["axes"]
    shape = [len(axes[n]) for n in AXIS_NAMES]
    nodes = [(1, 2, 3, 4), (4, 16, 4, 8), (0, 0, 0, 0), (2, 8, 2, 4)]
    for ix in nodes:
        flat = 0
        for d, i in enumerate(ix):
            flat = flat * shape[d] + i
        point = tuple(axes[n][i] for n, i in zip(AXIS_NAMES, ix))
        truth = evaluate_point(point)
        for kind in SCENARIOS:
            assert grid["scenarios"][kind]["W_net_kW"][flat] == pytest.approx(truth[kind]["W_net_kW"], rel=1e-10)


def test_reference_points_for_the_web_client(grid):
    assert len(grid["reference_points"]) == 8
    for r in grid["reference_points"]:
        for kind in SCENARIOS:
            approx = interpolate(grid["axes"], grid["scenarios"][kind]["W_net_kW"], tuple(r["point"]))
            assert approx == pytest.approx(r["interpolated"][kind]["W_net_kW"], rel=1e-9)


def test_base_point_is_the_calibration_operating_point(grid):
    assert grid["base_point"] == {
        "ambient_C": 30.0,
        "pressure_ratio": 10.2,
        "tit_C": 1050.0,
        "load_factor": 1.0,
    }
