"""Deterministic export: byte-identical runs, 300 DPI, checksums, no host data."""

import hashlib
import json
import re
from pathlib import Path

import pytest
from PIL import Image

from pipeline.calibration import REPO_ROOT
from pipeline.export import dumps_csv, dumps_json, fmt_float, sha256_file
from pipeline.run import run
from pipeline.verify_determinism import compare

ARTIFACTS = REPO_ROOT / "artifacts"


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    d = tmp_path_factory.mktemp("artefacts")
    run(d, include_surrogate=False)
    return d


def test_two_consecutive_runs_are_byte_identical(out, tmp_path):
    run(tmp_path, include_surrogate=False)
    assert compare(out, tmp_path) == []


def test_png_figures_are_300_dpi(out):
    pngs = sorted((out / "figures").glob("*.png"))
    assert len(pngs) == 5
    for p in pngs:
        with Image.open(p) as im:
            assert im.info["dpi"][0] == pytest.approx(300.0, abs=0.01)
            assert im.size[0] >= 2400


def test_checksums_match_files(out):
    data = json.loads((out / "checksums.json").read_text())
    assert data["algorithm"] == "sha256"
    assert "checksums.json" not in data["files"]
    on_disk = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()} - {"checksums.json"}
    assert set(data["files"]) == on_disk
    for name, digest in data["files"].items():
        assert digest == hashlib.sha256((out / name).read_bytes()).hexdigest()
        assert digest == sha256_file(out / name)


def test_no_timestamps_hostnames_or_absolute_paths(out):
    bad = re.compile(r"/Users/|/Volumes/|/tmp/|/var/folders|\d{4}-\d{2}-\d{2}T\d{2}:")
    for p in out.rglob("*"):
        if p.suffix in {".json", ".csv"}:
            assert not bad.search(p.read_text()), p.name
    for p in (out / "figures").glob("*.png"):
        raw = p.read_bytes()
        assert b"Software" not in raw and b"Creation Time" not in raw and b"/Users/" not in raw


def test_expected_artefacts_exist(out):
    names = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    assert {"calibration.json", "scenarios.json", "economics.json", "sweeps.json",
            "sweeps_ambient.csv", "sweeps_pressure_ratio.csv", "sweeps_tit.csv",
            "checksums.json"} <= names


def test_csv_shape_and_float_formatting(out):
    lines = (out / "sweeps_ambient.csv").read_text().splitlines()
    assert lines[0].startswith("scenario,variable,value")
    assert len(lines) == 1 + 12 * 4
    assert "\r" not in (out / "sweeps_ambient.csv").read_text()


def test_float_formatter_is_stable():
    assert fmt_float(0.1 + 0.2) == 0.3
    assert dumps_json({"b": 1.0 / 3.0, "a": [1, 2.5]}) == dumps_json({"a": [1, 2.5], "b": 1.0 / 3.0})
    assert dumps_csv([{"x": 1.0 / 3.0, "y": None, "z": True}], ("x", "y", "z")) == "x,y,z\n0.333333333333,,true\n"


def test_committed_artefacts_are_current(out):
    """Regenerate with `python -m pipeline.run` when pipeline code changes."""
    if not ARTIFACTS.exists():
        pytest.skip("artefacts not generated yet")
    skip = {"checksums.json", "surrogate_grid.json", "surrogate_error.json"}
    problems = [p for p in compare(ARTIFACTS, out) if p.split(": ")[-1] not in skip]
    assert problems == []


@pytest.mark.slow
def test_full_pipeline_including_surrogate_is_byte_identical_across_processes():
    from pipeline.verify_determinism import main

    assert main() == 0
