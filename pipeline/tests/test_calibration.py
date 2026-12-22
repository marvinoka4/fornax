"""Canaanland 2.4 MW calibration case against the author-supplied targets."""

import json
from pathlib import Path

import pytest

from pipeline.calibration import (
    REPO_ROOT,
    canaanland_inputs,
    render_markdown,
    run_calibration,
)
from pipeline.constants import (
    CALIBRATION_TOL_PERCENT_POINTS,
    ENERGY_TOL_KW,
    MASS_TOL_KG_S,
)
from pipeline.export import dumps_json

CAL = run_calibration()
ERRATA = Path(__file__).resolve().parents[1] / "data" / "errata.json"


def test_net_output_hits_the_rated_value():
    assert CAL["solution"]["W_net_kW"] == pytest.approx(2400.0, abs=1e-6)


def test_compressor_outlet_pressure():
    p = CAL["pressures"]
    assert p["P2_engine_kPa"] == pytest.approx(10.2 * 101.325, abs=1e-9)
    assert p["P2_engine_kPa"] == pytest.approx(1033.52, abs=0.0051)
    # Reported difference from the thesis value, not hidden.
    assert p["P2_difference_kPa"] == pytest.approx(1033.515 - 1033.49, abs=1e-9)


def test_thermal_efficiency_against_target():
    d = CAL["deviations_percentage_points"]["net_thermal"]
    assert abs(d) <= CALIBRATION_TOL_PERCENT_POINTS


def test_exergy_efficiency_against_target():
    dev = CAL["deviations_percentage_points"]
    # Headline basis is total exergy input.
    assert abs(dev["exergy_total_input_basis"]) <= CALIBRATION_TOL_PERCENT_POINTS
    # The fuel-stream basis is reported alongside with its larger deviation.
    assert dev["exergy_fuel_basis"] > CALIBRATION_TOL_PERCENT_POINTS
    assert CAL["targets_engine_verified"] is True


def test_closure_gates():
    c = CAL["closure"]
    assert c["passes"]
    assert c["max_mass_residual_kg_s"] < MASS_TOL_KG_S
    assert c["max_energy_residual_kW"] < ENERGY_TOL_KW
    assert abs(c["plant_mass_residual_kg_s"]) < MASS_TOL_KG_S
    assert abs(c["plant_energy_residual_kW"]) < ENERGY_TOL_KW


def test_every_irreversibility_is_non_negative():
    """Companion check to errata E2: no negative I_k, unlike the 2017 Table 6."""
    for row in CAL["components"]:
        assert row["irreversibility_kW"] >= 0.0, row["component"]
    assert CAL["closure"]["min_irreversibility_balance_kW"] > 0.0
    assert CAL["closure"]["min_irreversibility_entropy_kW"] > 0.0


def test_calibration_inputs_are_the_supplied_values():
    i = canaanland_inputs(1.0)
    assert i.T_amb == pytest.approx(303.15)
    assert i.P_amb == pytest.approx(101325.0)
    assert i.pressure_ratio == 10.2
    assert i.TIT == pytest.approx(1323.15)
    assert (i.eta_ac, i.eta_fc, i.eta_gt, i.eta_comb) == (0.82, 0.80, 0.85, 0.98)
    assert i.dp_comb_fraction == 0.03
    assert i.p_exhaust == pytest.approx(103350.0)
    assert (i.eta_mech_gen, i.eta_motor) == (0.96, 0.95)
    assert i.T_fuel == pytest.approx(307.15)
    assert i.P_fuel_in == pytest.approx(300000.0)
    assert i.P_fuel_out == pytest.approx(1500000.0)


def test_calibration_is_deterministic():
    assert dumps_json(run_calibration()) == dumps_json(CAL)


def test_committed_artefacts_are_current():
    """Fails when pipeline code changes without regenerating artefacts/docs."""
    committed = (REPO_ROOT / "artifacts" / "calibration.json").read_text(encoding="utf-8")
    assert committed == dumps_json(CAL)
    doc = (REPO_ROOT / "docs" / "calibration.md").read_text(encoding="utf-8")
    assert doc == render_markdown(CAL) + "\n"


def test_errata_engine_checks_match_the_run():
    data = json.loads(ERRATA.read_text(encoding="utf-8"))
    entries = {e["id"]: e for e in data["entries"]}
    assert set(entries) == {"E1", "E2", "E3", "E4", "E5"}
    assert entries["E1"]["status"] == "engine-verified"
    check = entries["E1"]["engine_check"]
    assert check["net_thermal_efficiency_percent"] == pytest.approx(
        CAL["efficiencies_percent"]["net_thermal_LHV"], rel=1e-11
    )
    assert entries["E2"]["engine_check"]["minimum_I_k_kW"] > 0.0
    for e in entries.values():
        assert e["source"] == "author-supplied"
