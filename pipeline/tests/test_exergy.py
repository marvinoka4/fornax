"""Chemical and physical exergy, Szargut data integrity."""

import json
import math
from pathlib import Path

import pytest

from pipeline.constants import R_KJ_PER_KMOL_K
from pipeline.exergy import (
    DEFAULT_ENV,
    EX_CH_STANDARD,
    Environment,
    chemical_exergy,
    physical_exergy,
    reference_consistency_defect,
    total_exergy,
)
from pipeline.fluids import DRY_AIR, PURE_CH4, SPECIES, Composition

DATA = Path(__file__).resolve().parents[1] / "data" / "szargut_1988.json"


def test_szargut_values_as_supplied():
    assert EX_CH_STANDARD == {
        "CH4": 831650.0,
        "CO2": 19870.0,
        "H2O": 9500.0,
        "O2": 3970.0,
        "N2": 720.0,
        "C2H6": 1495040.0,
        "C3H8": 2154000.0,
    }


def test_every_szargut_value_has_a_citation():
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    assert "Szargut" in raw["citation"] and "1988" in raw["citation"]
    for sp in SPECIES:
        entry = raw["values_kJ_per_kmol"][sp]
        assert "Szargut" in entry["source"] and "1988" in entry["source"]


def test_pure_methane_chemical_exergy_is_the_tabulated_value():
    assert chemical_exergy(PURE_CH4) == pytest.approx(831650.0, abs=1e-9)


def test_dry_air_chemical_exergy_hand_calculation():
    # ex_ch = 0.79*720 + 0.21*3970 + R T0 (0.79 ln 0.79 + 0.21 ln 0.21)
    t0 = DEFAULT_ENV.T0
    expected = (
        0.79 * 720.0
        + 0.21 * 3970.0
        + R_KJ_PER_KMOL_K * t0 * (0.79 * math.log(0.79) + 0.21 * math.log(0.21))
    )
    # The model mixing term equals the ideal R T0 sum x ln x to within the
    # real-gas (second virial) deviation, about 0.3 kJ/kmol for air at 1 atm.
    assert chemical_exergy(DRY_AIR) == pytest.approx(expected, abs=0.5)


def test_physical_exergy_is_zero_at_dead_state():
    flue = Composition.from_moles({"N2": 0.75, "O2": 0.13, "CO2": 0.04, "H2O": 0.08})
    for comp in (DRY_AIR, PURE_CH4, flue):
        assert physical_exergy(comp, DEFAULT_ENV.T0, DEFAULT_ENV.P0) == pytest.approx(
            0.0, abs=1e-9
        )


@pytest.mark.parametrize("T,p", [(303.15, 6.0e5), (700.0, 101325.0), (1323.0, 1.0e6)])
def test_physical_exergy_positive_at_or_above_ambient_pressure(T, p):
    assert physical_exergy(DRY_AIR, T, p) > 0.0


def test_physical_exergy_of_air_below_dead_temperature_is_positive():
    assert physical_exergy(DRY_AIR, 280.0, 101325.0) > 0.0


def test_total_is_sum_of_parts():
    T, p = 900.0, 5.0e5
    assert total_exergy(DRY_AIR, T, p) == pytest.approx(
        physical_exergy(DRY_AIR, T, p) + chemical_exergy(DRY_AIR), abs=1e-9
    )


def test_reference_consistency_defect_is_small_and_reported():
    """Szargut exergies versus the property model at the 30 C dead state.

    The defect is the per-kmol-CH4 difference between the exergy-balance and
    entropy-generation routes in the combustor. It must stay below 0.01 % of
    the CH4 chemical exergy.
    """
    defect = reference_consistency_defect(Environment())
    assert abs(defect) / EX_CH_STANDARD["CH4"] < 1e-4
