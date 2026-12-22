"""Shared gas-turbine core: closure, scaling, trends, derating."""

from dataclasses import replace

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pipeline.calibration import canaanland_inputs, w_net_target_kw
from pipeline.constants import ENERGY_TOL_KW, MASS_TOL_KG_S
from pipeline.errors import InfeasibleCaseError
from pipeline.gasturbine import (
    air_flow_for_net_power,
    derated_air_flow,
    solve_at_load,
    solve_gas_turbine,
)
from pipeline.verification import closure_report

N_AIR = air_flow_for_net_power(canaanland_inputs(), w_net_target_kw())
BASE = canaanland_inputs(N_AIR)


def kelvin(c):
    return c + 273.15


def test_base_case_closure_gates():
    r = solve_gas_turbine(BASE)
    report = closure_report(r.components)
    assert report.passes, report.failures()
    assert abs(r.mass_residual) < MASS_TOL_KG_S
    assert abs(r.energy_residual) < ENERGY_TOL_KW


def test_net_power_definition():
    r = solve_gas_turbine(BASE)
    expected = (r.W_turbine - r.W_air_compressor) * 0.96 - r.W_fuel_compressor / 0.95
    assert r.W_net == pytest.approx(expected, rel=1e-13)


def test_results_scale_linearly_with_air_flow():
    a = solve_gas_turbine(replace(BASE, n_air=1.0))
    b = solve_gas_turbine(replace(BASE, n_air=2.5))
    assert b.W_net == pytest.approx(2.5 * a.W_net, rel=1e-10)
    assert b.eta_thermal == pytest.approx(a.eta_thermal, rel=1e-12)


def test_pressure_chain_of_the_calibration_case():
    r = solve_gas_turbine(BASE)
    assert r.streams["air_compressed"].p == pytest.approx(10.2 * 101325.0)
    assert r.streams["products"].p == pytest.approx(0.97 * 10.2 * 101325.0)
    assert r.streams["exhaust"].p == pytest.approx(103350.0)


def test_net_power_falls_as_ambient_temperature_rises():
    powers = []
    for tc in (20, 25, 30, 35, 42):
        t = kelvin(tc)
        n = derated_air_flow(N_AIR, kelvin(30.0), 101325.0, t, 101325.0)
        powers.append(solve_gas_turbine(replace(BASE, T_amb=t, n_air=n)).W_net)
    assert powers == sorted(powers, reverse=True)
    assert powers[0] > powers[-1]


def test_efficiency_and_power_rise_with_tit():
    res = [solve_gas_turbine(replace(BASE, TIT=kelvin(c))) for c in (950, 1050, 1200)]
    assert res[0].W_net < res[1].W_net < res[2].W_net
    assert res[0].eta_thermal < res[1].eta_thermal < res[2].eta_thermal


def test_efficiency_rises_with_pressure_ratio_over_the_working_range():
    # At TIT 1050 C the efficiency rises from PR 6 to 16 and flattens near 18.
    eff = {pr: solve_gas_turbine(replace(BASE, pressure_ratio=pr)).eta_thermal for pr in (6, 10, 14, 16)}
    assert eff[6] < eff[10] < eff[14] < eff[16]


def test_part_load_reaches_target_and_lowers_efficiency():
    full = solve_gas_turbine(BASE)
    part = solve_at_load(BASE, 0.7)
    assert part.W_net == pytest.approx(0.7 * full.W_net, rel=1e-8)
    assert part.eta_thermal < full.eta_thermal
    assert part.inputs.TIT < BASE.TIT
    assert closure_report(part.components).passes


@pytest.mark.parametrize("load", [0.0, -0.1, 1.5])
def test_load_factor_outside_range_is_infeasible(load):
    with pytest.raises(InfeasibleCaseError):
        solve_at_load(BASE, load)


def test_tit_below_compressor_discharge_is_infeasible():
    with pytest.raises(InfeasibleCaseError):
        solve_gas_turbine(replace(BASE, TIT=300.0))


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    t_c=st.floats(20.0, 42.0),
    pr=st.floats(6.0, 18.0),
    tit_c=st.floats(950.0, 1200.0),
)
def test_closure_over_operating_envelope(t_c, pr, tit_c):
    t = kelvin(t_c)
    n = derated_air_flow(N_AIR, kelvin(30.0), 101325.0, t, 101325.0)
    r = solve_gas_turbine(
        replace(BASE, T_amb=t, pressure_ratio=pr, TIT=kelvin(tit_c), n_air=n)
    )
    report = closure_report(r.components)
    assert report.passes, report.failures()
    assert abs(r.mass_residual) < MASS_TOL_KG_S
    assert abs(r.energy_residual) < ENERGY_TOL_KW
