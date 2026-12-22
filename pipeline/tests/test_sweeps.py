"""Parametric sweeps: grids, coverage, closure at every point."""

import pytest

from pipeline.hrsg import HRSGParams
from pipeline.scenarios import SteamCycleParams
from pipeline.sweeps import (
    AMBIENT_GRID_C,
    PRESSURE_RATIO_GRID,
    ROW_COLUMNS,
    SCENARIOS,
    TIT_GRID_C,
    sweep,
    sweep_all,
)

ALL = sweep_all()


def test_grids_cover_the_required_ranges():
    assert (AMBIENT_GRID_C[0], AMBIENT_GRID_C[-1]) == (20.0, 42.0)
    assert (PRESSURE_RATIO_GRID[0], PRESSURE_RATIO_GRID[-1]) == (6.0, 18.0)
    assert (TIT_GRID_C[0], TIT_GRID_C[-1]) == (950.0, 1200.0)


def test_every_grid_point_is_present_for_every_scenario():
    for variable, grid in (
        ("ambient_C", AMBIENT_GRID_C),
        ("pressure_ratio", PRESSURE_RATIO_GRID),
        ("tit_C", TIT_GRID_C),
    ):
        rows = ALL[variable]
        assert len(rows) == len(grid) * len(SCENARIOS)
        for kind in SCENARIOS:
            assert [r["value"] for r in rows if r["scenario"] == kind] == list(grid)


def test_closure_gates_hold_at_every_sweep_point():
    for rows in ALL.values():
        for r in rows:
            assert r["feasible"], (r["scenario"], r["variable"], r["value"], r["flags"])
            assert r["closure_passes"], r
            assert r["max_mass_residual_kg_s"] < 1e-9
            assert r["max_energy_residual_kW"] < 1e-6
            assert r["min_irreversibility_kW"] >= -1e-6


def test_rows_use_the_declared_columns():
    for rows in ALL.values():
        for r in rows:
            assert set(r) <= set(ROW_COLUMNS)


def test_ambient_trend_for_each_scenario():
    for kind in ("OCGT", "CCGT", "CCHP"):
        p = [r["W_net_kW"] for r in ALL["ambient_C"] if r["scenario"] == kind]
        assert p == sorted(p, reverse=True), kind
    # With IAC the compressor inlet is held at 15 C, so output is nearly flat.
    p = [r["W_net_kW"] for r in ALL["ambient_C"] if r["scenario"] == "CCHP+IAC"]
    assert (max(p) - min(p)) / max(p) < 0.01


def test_iac_gain_grows_with_ambient_temperature():
    off = {r["value"]: r["W_net_kW"] for r in ALL["ambient_C"] if r["scenario"] == "CCHP"}
    on = {r["value"]: r["W_net_kW"] for r in ALL["ambient_C"] if r["scenario"] == "CCHP+IAC"}
    gain = {t: on[t] / off[t] - 1.0 for t in off}
    assert gain[42.0] > gain[30.0] > gain[20.0] > 0.0


def test_ccgt_always_beats_ocgt_efficiency():
    for rows in ALL.values():
        by = {}
        for r in rows:
            by.setdefault(r["value"], {})[r["scenario"]] = r["eta_thermal_percent"]
        for v, d in by.items():
            assert d["CCGT"] > d["OCGT"], v


def test_flagged_clamp_rows_are_kept():
    steam = SteamCycleParams(hrsg=HRSGParams(stack_min=190.0 + 273.15))
    rows = sweep("pressure_ratio", (8.0, 12.0), scenarios=("CCGT",), steam=steam)
    assert len(rows) == 2 and all(r["feasible"] for r in rows)
    assert all("clamped" in r["flags"] for r in rows)


def test_infeasible_points_are_listed_with_a_reason_not_dropped():
    rows = sweep("tit_C", (300.0, 1050.0), scenarios=("OCGT",))
    assert len(rows) == 2
    bad = rows[0]
    assert bad["feasible"] is False and "infeasible" in bad["flags"]
    assert rows[1]["feasible"] is True
