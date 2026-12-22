"""Scenario 2: CCGT with single-pressure HRSG and steam Rankine cycle."""

from dataclasses import replace

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pipeline.calibration import canaanland_inputs, w_net_target_kw
from pipeline.constants import ENERGY_TOL_KW, MASS_TOL_KG_S, REACTING_ROUTE_TOL_FRACTION
from pipeline.gasturbine import air_flow_for_net_power, derated_air_flow
from pipeline.scenarios import ccgt, component_table, format_component_table, ocgt

N_AIR = air_flow_for_net_power(canaanland_inputs(), w_net_target_kw())
BASE = canaanland_inputs(N_AIR)


def test_combined_efficiency_exceeds_ocgt_at_base_case():
    o, c = ocgt(BASE), ccgt(BASE)
    assert c.eta_thermal > o.eta_thermal
    assert c.W_net > o.W_net
    assert c.eta_exergy > o.eta_exergy
    assert c.fuel_lhv_power == pytest.approx(o.fuel_lhv_power, rel=1e-14)


def test_closure_gates_on_every_component():
    c = ccgt(BASE)
    assert c.closure.components == 12
    assert c.closure.passes, c.closure.failures()
    names = {x.name for x in c.components}
    assert {"HRSG", "steam turbine", "condenser", "feed pump"} <= names
    assert all(x.irreversibility >= 0.0 for x in c.components)


def test_plant_level_residuals():
    c = ccgt(BASE)
    assert abs(c.mass_residual) < MASS_TOL_KG_S
    assert abs(c.energy_residual) < ENERGY_TOL_KW
    assert abs(c.balance.residual) < ENERGY_TOL_KW
    limit = REACTING_ROUTE_TOL_FRACTION * c.balance.exergy_in
    assert abs(c.balance.residual_entropy_route) < limit


def test_hrsg_pinch_and_stack():
    c = ccgt(BASE)
    assert c.extras["pinch_actual_K"] == pytest.approx(15.0, abs=1e-6)
    assert c.extras["stack_T_C"] >= 130.0
    assert c.extras["steam_turbine_exit_quality"] <= 1.0


def test_net_power_is_gas_plus_steam_contribution():
    c = ccgt(BASE)
    assert c.W_net == pytest.approx(
        c.extras["W_gas_turbine_net_kW"] + c.extras["W_steam_turbine_net_kW"], rel=1e-13
    )


def test_stack_clamp_case_is_flagged():
    i = replace(BASE, pressure_ratio=6.0, TIT=1200.0 + 273.15)
    c = ccgt(i)
    assert c.extras["stack_clamped"]
    assert c.extras["stack_T_C"] == pytest.approx(130.0, abs=1e-8)
    assert any("clamped" in f for f in c.flags)
    assert c.closure.passes


def test_exergy_balance_table_prints():
    print("\n" + format_component_table(component_table(ccgt(BASE))))


@settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(t_c=st.floats(20.0, 42.0), pr=st.floats(6.0, 18.0), tit_c=st.floats(950.0, 1200.0))
def test_ccgt_closure_over_operating_envelope(t_c, pr, tit_c):
    t = t_c + 273.15
    n = derated_air_flow(N_AIR, 303.15, 101325.0, t, 101325.0)
    c = ccgt(replace(BASE, T_amb=t, pressure_ratio=pr, TIT=tit_c + 273.15, n_air=n))
    assert c.closure.passes, c.closure.failures()
    assert c.extras["stack_T_C"] >= 130.0 - 1e-9
    assert abs(c.mass_residual) < MASS_TOL_KG_S
    assert abs(c.energy_residual) < ENERGY_TOL_KW
    assert abs(c.balance.residual) < ENERGY_TOL_KW
    assert c.eta_thermal > ocgt(replace(BASE, T_amb=t, pressure_ratio=pr, TIT=tit_c + 273.15, n_air=n)).eta_thermal
