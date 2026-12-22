"""Component balances: mass, energy, and two-route irreversibility."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pipeline.components import (
    Stream,
    compressor,
    heat_exchanger,
    mixer,
    power_conversion_loss,
    turbine,
)
from pipeline.constants import ENERGY_TOL_KW, IRREV_FLOOR_KW, MASS_TOL_KG_S
from pipeline.fluids import DRY_AIR, Composition

FLUE = Composition.from_moles({"N2": 0.75, "O2": 0.13, "CO2": 0.04, "H2O": 0.08})
AIR = Stream("air", DRY_AIR, 0.35, 303.15, 101325.0)
GAS = Stream("gas", FLUE, 0.36, 1323.15, 1.0e6)


def check(result):
    assert abs(result.mass_residual) < MASS_TOL_KG_S
    assert abs(result.energy_residual) < ENERGY_TOL_KW
    assert result.irreversibility >= -IRREV_FLOOR_KW
    assert result.irreversibility_entropy >= -IRREV_FLOOR_KW
    assert abs(result.route_difference) < ENERGY_TOL_KW


def test_compressor():
    r = compressor("ac", AIR, 10.2 * 101325.0, 0.82)
    check(r)
    assert r.work_in > 0.0
    assert r.irreversibility > 0.0
    assert r.outlets[0].T > 600.0


def test_compressor_isentropic_limit_has_no_irreversibility():
    r = compressor("ac", AIR, 8.0 * 101325.0, 1.0)
    check(r)
    assert abs(r.irreversibility) < 1e-6


def test_turbine():
    r = turbine("gt", GAS, 103350.0, 0.85)
    check(r)
    assert r.work_out > 0.0
    assert r.irreversibility > 0.0


def test_mixer_of_unlike_streams():
    air_hot = Stream("air hot", DRY_AIR, 0.20, 650.0, 1.0e6)
    r = mixer("mix", (air_hot, Stream("gas", FLUE, 0.10, 900.0, 1.0e6)), 1.0e6)
    check(r)
    assert r.irreversibility > 0.0


def test_heat_exchanger():
    hot = Stream("hot", FLUE, 0.36, 800.0, 103350.0)
    cold = Stream("cold", DRY_AIR, 0.30, 400.0, 1.0e6)
    r = heat_exchanger("hx", hot, cold, duty=3000.0, dp_hot=2000.0)
    check(r)
    assert r.outlets[0].T < hot.T < 1e4 and r.outlets[1].T > cold.T


def test_heat_exchanger_temperature_cross_is_detected():
    hot = Stream("hot", FLUE, 0.36, 500.0, 103350.0)
    cold = Stream("cold", DRY_AIR, 0.30, 400.0, 1.0e6)
    # The duty drives the cold outlet above the hot inlet: a temperature cross.
    r = heat_exchanger("hx", hot, cold, duty=1500.0)
    assert r.outlets[1].T > hot.T
    assert r.irreversibility < -IRREV_FLOOR_KW
    assert r.irreversibility_entropy < -IRREV_FLOOR_KW


def test_power_conversion_loss():
    r = power_conversion_loss("gen", 1000.0, 0.96)
    check(r)
    assert r.irreversibility == pytest.approx(40.0, abs=1e-12)
    assert r.work_out == pytest.approx(960.0)


@settings(max_examples=60, deadline=None)
@given(
    T=st.floats(280.0, 500.0),
    ratio=st.floats(1.5, 20.0),
    eta=st.floats(0.6, 1.0),
    n=st.floats(0.01, 5.0),
)
def test_compressor_properties(T, ratio, eta, n):
    inlet = Stream("in", DRY_AIR, n, T, 101325.0)
    check(compressor("c", inlet, ratio * 101325.0, eta))


@settings(max_examples=60, deadline=None)
@given(
    T=st.floats(800.0, 1500.0),
    ratio=st.floats(1.5, 15.0),
    eta=st.floats(0.6, 1.0),
    n=st.floats(0.01, 5.0),
)
def test_turbine_properties(T, ratio, eta, n):
    inlet = Stream("in", FLUE, n, T, 101325.0 * ratio)
    check(turbine("t", inlet, 101325.0, eta))


@settings(max_examples=60, deadline=None)
@given(
    t1=st.floats(300.0, 1400.0),
    t2=st.floats(300.0, 1400.0),
    n1=st.floats(0.01, 3.0),
    n2=st.floats(0.01, 3.0),
)
def test_mixer_properties(t1, t2, n1, n2):
    a = Stream("a", DRY_AIR, n1, t1, 5.0e5)
    b = Stream("b", FLUE, n2, t2, 5.0e5)
    check(mixer("m", (a, b), 5.0e5))
