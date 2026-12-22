"""Smoke tests: the environment imports and CoolProp reproduces IAPWS values."""

import sys

import pytest
from CoolProp.CoolProp import PropsSI


def test_python_version():
    assert sys.version_info[:2] == (3, 12)


def test_water_critical_point_matches_iapws():
    # IAPWS critical constants for ordinary water: Tc = 647.096 K, pc = 22.064 MPa.
    assert PropsSI("Tcrit", "Water") == pytest.approx(647.096, abs=1e-3)
    assert PropsSI("pcrit", "Water") == pytest.approx(22.064e6, rel=1e-6)


def test_water_saturation_at_one_atmosphere():
    # IAPWS-95 saturation temperature at 101.325 kPa is 373.124 K (99.974 C).
    t_sat = PropsSI("T", "P", 101325.0, "Q", 0, "Water")
    assert t_sat == pytest.approx(373.124, abs=5e-3)
