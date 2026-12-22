"""Errata audit data: schema, provenance and the Second Law companion check."""

import json
from pathlib import Path

import pytest

from pipeline.calibration import REPO_ROOT, run_calibration

ERRATA = Path(__file__).resolve().parents[1] / "data" / "errata.json"
STATUSES = {"author-supplied", "engine-verified", "deviates"}
REQUIRED = {"id", "title", "location", "finding", "source", "status", "engine_check"}


@pytest.fixture(scope="module")
def entries():
    return {e["id"]: e for e in json.loads(ERRATA.read_text(encoding="utf-8"))["entries"]}


def test_five_entries_with_the_required_fields(entries):
    assert list(entries) == ["E1", "E2", "E3", "E4", "E5"]
    for e in entries.values():
        assert REQUIRED <= set(e)
        assert e["status"] in STATUSES
        assert e["source"] == "author-supplied" or "TODO(source)" in e["source"]
        assert e["finding"].strip()


def test_no_entry_carries_an_unsourced_guess(entries):
    for e in entries.values():
        assert "TODO(source)" not in json.dumps(e) or e["status"] == "author-supplied"


def test_e1_quotes_the_author_supplied_values(entries):
    e1 = entries["E1"]
    assert e1["reported_value_percent"] == 94.11
    assert e1["corrected_exergy_efficiency_percent"] == 24.59
    assert e1["corrected_thermal_efficiency_percent"] == 25.68


def test_e2_quotes_the_negative_irreversibilities(entries):
    assert entries["E2"]["reported_values_kJ_per_h"] == {
        "turbine": -9423044,
        "mixer": -53103,
        "gas compressor": -0.03,
    }


def test_e5_states_the_balanced_reaction(entries):
    assert "CH4 + 2 O2 -> CO2 + 2 H2O" in entries["E5"]["finding"]


def test_e2_companion_all_fornax_irreversibilities_are_non_negative(entries):
    cal = run_calibration()
    ik = [r["irreversibility_kW"] for r in cal["components"] if r["component"] != "exhaust loss"]
    assert min(ik) >= 0.0
    assert entries["E2"]["engine_check"]["minimum_I_k_kW"] == pytest.approx(min(ik), rel=1e-9)
    assert entries["E2"]["engine_check"]["components_checked"] == len(ik)


def test_e1_status_follows_the_calibration_run(entries):
    cal = run_calibration()
    expected = "engine-verified" if cal["targets_engine_verified"] else "deviates"
    assert entries["E1"]["status"] == expected


def test_web_data_is_a_byte_copy_of_the_artefacts():
    src, dst = REPO_ROOT / "artifacts", REPO_ROOT / "web" / "public" / "data"
    if not dst.exists():
        pytest.skip("web data not synced")
    a = {p.relative_to(src).as_posix(): p.read_bytes() for p in src.rglob("*") if p.is_file()}
    b = {p.relative_to(dst).as_posix(): p.read_bytes() for p in dst.rglob("*") if p.is_file()}
    assert a == b, "run python scripts/sync_artifacts.py"
