"""Scenario 3: CCHP with an exhaust-fired absorption chiller and optional IAC."""

from dataclasses import replace

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pipeline.calibration import canaanland_inputs, w_net_target_kw
from pipeline.constants import ENERGY_TOL_KW, MASS_TOL_KG_S, REACTING_ROUTE_TOL_FRACTION
from pipeline.gasturbine import air_flow_for_net_power, derated_air_flow
from pipeline.humid import moist_air
from pipeline.scenarios import CCHPParams, cchp, component_table, format_component_table, ocgt

N_AIR = air_flow_for_net_power(canaanland_inputs(), w_net_target_kw())
P0 = 101325.0
RH = 0.65


def case(t_c=38.0, rh=RH, **kw):
    T = t_c + 273.15
    base = canaanland_inputs(N_AIR)
    return replace(
        base,
        T_amb=T,
        n_air=derated_air_flow(N_AIR, 303.15, P0, T, P0),
        air=moist_air(T, P0, rh),
        **kw,
    )


def assert_plant_closes(r):
    assert r.closure.passes, r.closure.failures()
    assert abs(r.mass_residual) < MASS_TOL_KG_S
    assert abs(r.energy_residual) < ENERGY_TOL_KW
    assert abs(r.balance.residual) < ENERGY_TOL_KW
    limit = REACTING_ROUTE_TOL_FRACTION * r.balance.exergy_in
    assert abs(r.balance.residual_entropy_route) < limit


def test_cchp_without_iac_is_a_valid_plant():
    r = cchp(case(), iac=False)
    assert r.kind == "CCHP"
    assert_plant_closes(r)
    assert r.extras["cooling_iac_kW"] == 0.0
    assert r.extras["cooling_total_kW"] == pytest.approx(1.15 * r.extras["driving_heat_kW"], rel=1e-13)
    assert r.extras["stack_T_C"] == pytest.approx(150.0)
    # With no heating duty the EUF is (W_net + cooling) / fuel LHV.
    assert r.energy_utilisation_factor == pytest.approx(
        (r.W_net + r.Q_cool_useful) / r.fuel_lhv_power, rel=1e-13
    )
    assert r.energy_utilisation_factor > 3.0 * r.eta_thermal


def test_iac_raises_net_power_at_42c_ambient():
    inp = case(42.0)
    off, on = cchp(inp, iac=False), cchp(inp, iac=True)
    assert on.kind == "CCHP+IAC"
    assert on.W_net > off.W_net
    assert on.extras["inlet_T_C"] == pytest.approx(15.0)
    assert on.extras["condensate_kg_s"] > 0.0
    assert on.extras["iac_latent_kW"] > 0.0
    assert_plant_closes(on)


def test_iac_cooling_is_taken_from_the_chiller_capacity():
    on = cchp(case(38.0), iac=True)
    x = on.extras
    assert x["cooling_iac_kW"] + x["cooling_useful_kW"] == pytest.approx(x["cooling_total_kW"], rel=1e-13)
    assert x["iac_latent_kW"] + x["iac_sensible_kW"] == pytest.approx(x["cooling_iac_kW"], rel=1e-12)
    assert x["heating_useful_kW"] == 0.0


def test_net_power_matches_gas_turbine_output():
    r = cchp(case(38.0), iac=True)
    assert r.W_net == pytest.approx(r.extras["W_gas_turbine_net_kW"], rel=1e-14)


def test_iac_inactive_when_ambient_is_at_or_below_target():
    r = cchp(case(15.0), iac=True)
    assert r.kind == "CCHP"
    assert any("inactive" in f for f in r.flags)


def test_capacity_limited_iac_raises_the_inlet_temperature():
    r = cchp(case(38.0), iac=True, params=CCHPParams(cop=0.12))
    assert r.extras["inlet_T_C"] > 15.0 + 1e-6
    assert r.extras["inlet_T_C"] < 38.0
    assert r.extras["cooling_useful_kW"] == pytest.approx(0.0, abs=1e-5)
    assert any("capacity" in f for f in r.flags)
    assert_plant_closes(r)


def test_cchp_beats_ocgt_on_energy_utilisation():
    inp = case(38.0)
    assert cchp(inp, iac=True).energy_utilisation_factor > ocgt(inp).eta_thermal


def test_printed_exergy_table():
    print("\n" + format_component_table(component_table(cchp(case(38.0), iac=True))))


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(t_c=st.floats(20.0, 42.0), pr=st.floats(6.0, 18.0), tit_c=st.floats(950.0, 1200.0), iac=st.booleans())
def test_cchp_closure_over_operating_envelope(t_c, pr, tit_c, iac):
    r = cchp(case(t_c, pressure_ratio=pr, TIT=tit_c + 273.15), iac=iac)
    assert_plant_closes(r)
    assert r.extras["stack_T_C"] == pytest.approx(150.0)
