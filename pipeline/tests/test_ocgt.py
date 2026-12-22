"""Scenario 1: OCGT exergy balance."""

from dataclasses import replace

import pytest

from pipeline.calibration import canaanland_inputs, w_net_target_kw
from pipeline.constants import ENERGY_TOL_KW, REACTING_ROUTE_TOL_FRACTION
from pipeline.gasturbine import air_flow_for_net_power, derated_air_flow
from pipeline.scenarios import component_table, format_component_table, ocgt

N_AIR = air_flow_for_net_power(canaanland_inputs(), w_net_target_kw())
BASE = canaanland_inputs(N_AIR)


def test_exergy_input_equals_useful_plus_destruction_plus_loss():
    r = ocgt(BASE)
    assert abs(r.balance.residual) < ENERGY_TOL_KW


def test_entropy_route_balance_closes_within_reference_defect():
    r = ocgt(BASE)
    limit = REACTING_ROUTE_TOL_FRACTION * r.balance.exergy_in
    assert abs(r.balance.residual_entropy_route) < limit


def test_closure_gates_on_every_component():
    r = ocgt(BASE)
    assert r.closure.passes, r.closure.failures()
    assert r.closure.components == 6


def test_balance_uses_physical_and_chemical_parts():
    b = ocgt(BASE).balance
    assert b.fuel_chemical > 0.99 * b.exergy_in
    assert b.fuel_physical > 0.0
    assert b.exhaust_physical > 0.0 and b.exhaust_chemical > 0.0
    # Chemical exergy of the fuel is n_f x 831,650 kJ/kmol (pure CH4).
    n_f = ocgt(BASE).core.streams["fuel_in"].n_dot
    assert b.fuel_chemical == pytest.approx(n_f * 831650.0, rel=1e-12)


def test_combustor_is_the_largest_destroyer():
    d = ocgt(BASE).balance.destruction
    assert max(d, key=d.get) == "combustor"
    assert all(v >= 0.0 for v in d.values())


def test_component_table_rows_and_totals():
    r = ocgt(BASE)
    rows = component_table(r)
    assert [x["component"] for x in rows] == [
        "air compressor",
        "fuel compressor",
        "fuel compressor motor",
        "combustor",
        "gas turbine",
        "mechanical and generator",
        "exhaust loss",
    ]
    shares = sum(x["share_of_fuel_exergy_percent"] for x in rows)
    useful = 100.0 * r.W_net / (r.balance.fuel_physical + r.balance.fuel_chemical)
    air_share = 100.0 * r.balance.air / (r.balance.fuel_physical + r.balance.fuel_chemical)
    assert shares + useful == pytest.approx(100.0 + air_share, abs=1e-9)
    print("\n" + format_component_table(rows))


@pytest.mark.parametrize("tc", [20.0, 30.0, 42.0])
def test_balance_closes_across_ambient(tc):
    t = tc + 273.15
    n = derated_air_flow(N_AIR, 303.15, 101325.0, t, 101325.0)
    r = ocgt(replace(BASE, T_amb=t, n_air=n))
    assert abs(r.balance.residual) < ENERGY_TOL_KW
    assert r.closure.passes, r.closure.failures()
