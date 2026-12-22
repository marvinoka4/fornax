"""Humid air, inlet air cooling coil and the absorption chiller."""

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pipeline.absorption import absorption_chiller, entropic_mean_temperature
from pipeline.components import Stream
from pipeline.constants import ENERGY_TOL_KW, MASS_TOL_KG_S
from pipeline.errors import InfeasibleCaseError
from pipeline.exergy import Environment
from pipeline.fluids import Composition
from pipeline.humid import dew_point, moist_air
from pipeline.iac import inlet_air_cooler
from pipeline.verification import closure_report

P = 101325.0
T_CHW = entropic_mean_temperature(280.15, 285.15)


def env(T):
    return Environment(T, P)


def test_dew_point_at_38c_65_percent():
    # Psychrometric chart: air at 38 C and 65 % RH has a dew point near 30.3 C.
    assert dew_point(311.15, P, 0.65) - 273.15 == pytest.approx(30.3, abs=0.15)


def test_moist_air_composition_sums_to_one_and_keeps_dry_ratio():
    c = moist_air(311.15, P, 0.65)
    assert sum(c.x) == pytest.approx(1.0, abs=1e-12)
    assert c.get("O2") / c.get("N2") == pytest.approx(21.0 / 79.0, rel=1e-12)


def test_entropic_mean_temperature_between_end_points():
    assert 280.15 < T_CHW < 285.15


@pytest.mark.parametrize("T_amb", [303.15, 311.15])
def test_iac_to_15c_condenses_and_closes(T_amb):
    r = inlet_air_cooler("iac", 0.378, moist_air(T_amb, P, 0.65), T_amb, 288.15, P, T_CHW, env(T_amb))
    c = r.component
    assert r.condensing and r.condensate is not None and r.condensate.m_dot > 0.0
    assert r.condensate.T == pytest.approx(288.15)
    assert r.sensible_kW + r.latent_kW == pytest.approx(r.heat_removed, rel=1e-12)
    assert r.latent_kW > 0.0 and r.sensible_kW > 0.0
    assert abs(c.mass_residual) < MASS_TOL_KG_S
    assert abs(c.energy_residual) < ENERGY_TOL_KW
    assert c.irreversibility > 0.0
    assert abs(c.route_difference) < ENERGY_TOL_KW
    # Leaves saturated at 15 C: partial pressure of water close to psat(15 C).
    assert r.air_out.comp.get("H2O") * P == pytest.approx(1705.0, rel=0.01)


def test_iac_condensate_matches_dry_air_balance():
    r = inlet_air_cooler("iac", 0.378, moist_air(311.15, P, 0.65), 311.15, 288.15, P, T_CHW, env(311.15))
    air_in = r.component.inlets[0]
    dry_in = air_in.n_dot * (1.0 - air_in.comp.get("H2O"))
    dry_out = r.air_out.n_dot * (1.0 - r.air_out.comp.get("H2O"))
    assert dry_in == pytest.approx(dry_out, rel=1e-12)
    assert air_in.n_dot == pytest.approx(r.air_out.n_dot + r.condensate.n_dot, rel=1e-12)


def test_iac_above_dew_point_is_sensible_only():
    r = inlet_air_cooler("iac", 0.378, moist_air(298.15, P, 0.30), 298.15, 290.15, P, T_CHW, env(298.15))
    assert not r.condensing and r.condensate is None and r.latent_kW == 0.0
    assert closure_report([r.component]).passes


def test_iac_rejects_target_above_ambient_or_below_chilled_water():
    with pytest.raises(InfeasibleCaseError):
        inlet_air_cooler("iac", 0.3, moist_air(300.0, P, 0.5), 300.0, 305.0, P, T_CHW, env(300.0))
    with pytest.raises(InfeasibleCaseError):
        inlet_air_cooler("iac", 0.3, moist_air(300.0, P, 0.5), 300.0, 281.0, P, T_CHW, env(300.0))


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    T=st.floats(295.0, 316.0),
    rh=st.floats(0.2, 0.95),
    target=st.floats(286.0, 294.0),
    n=st.floats(0.05, 3.0),
)
def test_iac_properties(T, rh, target, n):
    r = inlet_air_cooler("iac", n, moist_air(T, P, rh), T, target, P, T_CHW, env(T))
    assert closure_report([r.component]).passes
    assert r.heat_removed > 0.0


EXHAUST = Stream(
    "exhaust",
    Composition.from_moles({"N2": 0.75, "O2": 0.13, "CO2": 0.04, "H2O": 0.08}),
    0.39,
    849.6,
    103350.0,
)


def test_chiller_energy_and_cop():
    r = absorption_chiller("chiller", EXHAUST, 423.15, 1.15, T_CHW, env(303.15))
    c = r.component
    assert r.cooling_duty == pytest.approx(1.15 * r.driving_heat, rel=1e-14)
    assert r.heat_rejected == pytest.approx(r.driving_heat + r.cooling_duty, rel=1e-14)
    assert r.stack.T == pytest.approx(423.15)
    assert abs(c.energy_residual) < ENERGY_TOL_KW
    assert abs(c.mass_residual) < MASS_TOL_KG_S
    assert c.irreversibility > 0.0
    assert abs(c.route_difference) < ENERGY_TOL_KW


def test_chiller_requires_hotter_exhaust_than_stack():
    with pytest.raises(InfeasibleCaseError):
        absorption_chiller("chiller", EXHAUST, 900.0, 1.15, T_CHW, env(303.15))


def test_dew_point_is_none_below_the_triple_point():
    from pipeline.steam import triple_point_pressure, saturation_pressure

    assert triple_point_pressure() == pytest.approx(611.655, abs=0.01)  # IAPWS-95 triple point
    P = 101325.0
    # Very dry air: vapour pressure below the triple point, so frost not dew.
    assert dew_point(293.15, P, 6.103515625e-05) is None
    rh_at_triple = triple_point_pressure() / saturation_pressure(303.15)
    assert dew_point(303.15, P, rh_at_triple * 1.01) is not None
    assert dew_point(303.15, P, rh_at_triple * 0.99) is None
