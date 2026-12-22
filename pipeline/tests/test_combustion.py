"""Stoichiometry, element balance and heating value."""

import json
from pathlib import Path

import pytest

from pipeline.combustion import (
    InsufficientOxidantError,
    complete_combustion,
    element_balance_residual,
    lhv_mass,
    lhv_molar,
    mass_of,
    oxygen_required,
)
from pipeline.fluids import LHV_CH4_KJ_PER_KG, MOLAR_MASS


def test_methane_reaction_is_balanced():
    # CH4 + 2 O2 -> CO2 + 2 H2O
    fuel, ox = {"CH4": 1.0}, {"O2": 2.0}
    products = complete_combustion(fuel, ox)
    assert products == {"CO2": 1.0, "H2O": 2.0}
    assert element_balance_residual({"CH4": 1.0, "O2": 2.0}, products) == 0.0
    assert oxygen_required(fuel) == 2.0


def test_methane_mass_balance_is_exact():
    products = complete_combustion({"CH4": 1.0}, {"O2": 2.0})
    assert mass_of({"CH4": 1.0, "O2": 2.0}) == pytest.approx(mass_of(products), abs=1e-12)


def test_excess_air_balances_by_element():
    fuel = {"CH4": 0.05}
    air = {"N2": 0.79 * 0.60, "O2": 0.21 * 0.60}
    products = complete_combustion(fuel, air)
    reactants = {**{k: v for k, v in air.items()}, "CH4": 0.05}
    assert element_balance_residual(reactants, products) < 1e-15
    assert products["O2"] == pytest.approx(0.21 * 0.60 - 0.10, abs=1e-15)
    assert products["N2"] == pytest.approx(0.79 * 0.60, abs=1e-15)


def test_mixed_fuel_with_inert_diluents_balances():
    fuel = {"CH4": 0.90, "CO2": 0.06, "N2": 0.04}
    air = {"N2": 0.79 * 12.0, "O2": 0.21 * 12.0}
    products = complete_combustion(fuel, air)
    reactants = dict(air)
    for sp, n in fuel.items():
        reactants[sp] = reactants.get(sp, 0.0) + n
    assert element_balance_residual(reactants, products) < 1e-13
    assert mass_of(reactants) == pytest.approx(mass_of(products), abs=1e-12)
    assert products["CO2"] == pytest.approx(0.90 + 0.06)


def test_insufficient_oxygen_raises():
    with pytest.raises(InsufficientOxidantError):
        complete_combustion({"CH4": 1.0}, {"O2": 1.5})


def test_lhv_matches_supplied_value():
    assert lhv_mass("CH4") == pytest.approx(LHV_CH4_KJ_PER_KG, rel=1e-12)
    assert lhv_molar("CH4") == pytest.approx(LHV_CH4_KJ_PER_KG * MOLAR_MASS["CH4"], rel=1e-12)
    assert lhv_molar("N2") == 0.0


def test_supplied_lhv_value_is_the_owner_value():
    assert LHV_CH4_KJ_PER_KG == 50009.66
