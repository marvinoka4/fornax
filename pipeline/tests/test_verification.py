"""Physics verification suite: gates on every scenario, properties, mutation checks."""

import json
import os
from dataclasses import replace

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pipeline import components as components_module
from pipeline import gasturbine as gasturbine_module
from pipeline.calibration import REPO_ROOT, canaanland_inputs
from pipeline.components import ComponentResult
from pipeline.constants import ENERGY_TOL_KW, MASS_TOL_KG_S
from pipeline.fluids import MOLAR_MASS
from pipeline.gasturbine import solve_at_load
from pipeline.scenarios import ocgt
from pipeline.sweeps import SCENARIOS, case_inputs, run_scenario, sweep_all
from pipeline.verification import closure_report
from pipeline.verification_report import build_verification_report

SWEEPS = sweep_all()
REPORT = build_verification_report(SWEEPS)


@pytest.mark.parametrize("kind", SCENARIOS)
def test_gates_hold_for_every_scenario_over_every_sweep_point(kind):
    s = REPORT["per_scenario"][kind]
    assert s["all_gates_pass"]
    assert s["points_feasible"] == s["points_checked"] == 38
    assert s["worst_mass_residual_kg_s"] < MASS_TOL_KG_S
    assert s["worst_energy_residual_kW"] < ENERGY_TOL_KW
    assert s["min_irreversibility_kW"] >= 0.0


def test_report_totals_and_limits():
    assert REPORT["all_gates_pass"]
    assert REPORT["total_points_checked"] == 152
    assert REPORT["limits"]["mass_residual_kg_s"] == 1e-9
    assert REPORT["limits"]["energy_residual_kW"] == 1e-6


def test_every_component_irreversibility_non_negative_by_both_routes():
    for kind, comps in REPORT["reference_case_components_38C"].items():
        for name, v in comps.items():
            assert v["irreversibility_balance_kW"] >= 0.0, (kind, name)
            assert v["irreversibility_entropy_kW"] >= 0.0, (kind, name)


MAX_EXAMPLES = int(os.environ.get("FORNAX_HYPOTHESIS_EXAMPLES", "40"))


@settings(max_examples=MAX_EXAMPLES, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    kind=st.sampled_from(SCENARIOS),
    t_c=st.floats(20.0, 42.0),
    pr=st.floats(6.0, 18.0),
    tit_c=st.floats(950.0, 1200.0),
    rh=st.floats(0.0, 0.95),
)
def test_closure_and_second_law_for_all_scenarios(kind, t_c, pr, tit_c, rh):
    r = run_scenario(kind, case_inputs(t_c, pr, tit_c, rh))
    assert r.closure.passes, r.closure.failures()
    assert abs(r.mass_residual) < MASS_TOL_KG_S
    assert abs(r.energy_residual) < ENERGY_TOL_KW
    assert abs(r.balance.residual) < ENERGY_TOL_KW
    assert 0.0 < r.eta_thermal < 1.0
    assert 0.0 < r.eta_exergy < 1.0
    assert all(c.irreversibility >= -1e-6 for c in r.components)


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(load=st.floats(0.4, 1.0), t_c=st.floats(20.0, 42.0))
def test_part_load_closure(load, t_c):
    inp = case_inputs(t_c)
    res = solve_at_load(inp, load)
    assert closure_report(res.components).passes


# --- mutation sanity checks: a broken model must be caught ------------------


def test_mutation_energy_imbalance_is_caught(monkeypatch):
    real = gasturbine_module.turbine

    def broken(*a, **k):
        r = real(*a, **k)
        return ComponentResult(r.name, r.inlets, r.outlets, work_out=r.work_out * 1.01, env=r.env)

    monkeypatch.setattr(gasturbine_module, "turbine", broken)
    assert not ocgt(case_inputs(30.0)).closure.passes


def test_mutation_mass_error_is_caught(monkeypatch):
    monkeypatch.setitem(MOLAR_MASS, "O2", MOLAR_MASS["O2"] + 1e-4)
    assert not ocgt(case_inputs(30.0)).closure.passes


def test_mutation_second_law_violation_is_caught(monkeypatch):
    real = components_module.mixture_s

    def broken(comp, T, p):
        return real(comp, T, p) - 0.002 * max(T - 800.0, 0.0)

    monkeypatch.setattr(components_module, "mixture_s", broken)
    monkeypatch.setattr(gasturbine_module, "solve_gas_turbine", gasturbine_module.solve_gas_turbine)
    # Stream.s_molar is cached per instance, so build a fresh result under the patch.
    from pipeline.components import Stream
    from pipeline.fluids import DRY_AIR

    s_in = Stream("in", DRY_AIR, 1.0, 1200.0, 1.0e6)
    s_out = Stream("out", DRY_AIR, 1.0, 1100.0, 1.0e6)
    comp = ComponentResult("mutant", (s_in,), (s_out,), heat_loss=s_in.H - s_out.H)
    assert comp.irreversibility_entropy != pytest.approx(comp.irreversibility, abs=1e-3)
    assert abs(comp.route_difference) > ENERGY_TOL_KW


def test_committed_verification_artefact_is_current():
    path = REPO_ROOT / "artifacts" / "verification.json"
    if not path.exists():
        pytest.skip("verification artefact not generated yet")
    committed = json.loads(path.read_text())
    assert committed["total_points_checked"] == REPORT["total_points_checked"]
    assert committed["all_gates_pass"] is True
