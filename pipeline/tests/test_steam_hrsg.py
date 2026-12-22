"""Steam properties, Rankine components and the HRSG pinch solver."""

from dataclasses import replace

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pipeline.calibration import canaanland_inputs, w_net_target_kw
from pipeline.components import Stream
from pipeline.constants import ENERGY_TOL_KW, IRREV_FLOOR_KW, MASS_TOL_KG_S
from pipeline.exergy import Environment
from pipeline.fluids import Composition, species_h, species_s
from pipeline.gasturbine import air_flow_for_net_power, solve_gas_turbine
from pipeline.hrsg import HRSGParams, solve_hrsg
from pipeline.rankine import condenser, pump, steam_turbine
from pipeline.steam import WaterStream, saturation_pressure, saturation_temperature
from pipeline.verification import closure_report

ENV = Environment(303.15, 101325.0)
P_COND = saturation_pressure(45.0 + 273.15)
EXHAUST_COMP = Composition.from_moles({"N2": 0.75, "O2": 0.13, "CO2": 0.04, "H2O": 0.08})


def condensate(n=1.0):
    return WaterStream.from_px("condensate", n, P_COND, 0.0)


def test_saturation_values_match_steam_tables():
    # Cengel and Boles steam tables (IAPWS-95 basis): Tsat(3 MPa) = 233.85 C, Psat(45 C) = 9.595 kPa.
    assert saturation_temperature(30.0e5) - 273.15 == pytest.approx(233.85, abs=0.02)
    assert saturation_pressure(318.15) == pytest.approx(9595.0, abs=2.0)


def test_water_vapour_shares_the_gas_reference_frame():
    for T, p in [(500.0, 1.0e5), (900.0, 3.0e5)]:
        w = WaterStream.from_pT("w", 1.0, p, T)
        assert w.h_molar == pytest.approx(species_h("H2O", T, p), abs=1e-6)
        assert w.s_molar == pytest.approx(species_s("H2O", T, p), abs=1e-9)


def test_liquid_water_exergy_is_positive_and_physical_part_vanishes_at_dead_state():
    ref = WaterStream.from_pT("ref", 1.0, ENV.P0, ENV.T0)
    assert ref.ex_ph(ENV) == pytest.approx(0.0, abs=1e-9)
    assert ref.ex_ch(ENV) > 0.0


def test_pump_work_close_to_v_dp_at_unit_efficiency():
    c = condensate()
    r = pump("pump", c, 30.0e5, 1.0, ENV)
    v = 1.0099e-3  # m3/kg at 45 C
    w_kj_per_kg = v * (30.0e5 - P_COND) / 1000.0
    assert r.work_in / 18.015 == pytest.approx(w_kj_per_kg, rel=0.01)
    assert abs(r.irreversibility) < 1e-6


def test_pump_with_losses_has_positive_irreversibility():
    r = pump("pump", condensate(1.5), 30.0e5, 0.75, ENV)
    assert r.irreversibility > 0.0 and r.irreversibility_entropy > 0.0
    assert abs(r.route_difference) < ENERGY_TOL_KW


def test_steam_turbine_and_condenser():
    inlet = WaterStream.from_pT("steam", 0.09, 30.0e5, 550.0 + 273.15)
    t = steam_turbine("st", inlet, P_COND, 0.80, ENV)
    c = condenser("cond", t.outlets[0], ENV)
    assert 0.8 < t.outlets[0].quality <= 1.0
    assert c.outlets[0].quality == pytest.approx(0.0)
    assert c.outlets[0].T == pytest.approx(318.15, abs=1e-6)
    assert closure_report([t, c]).passes


def exhaust(T=849.58, n=0.3784 + 0.0057, comp=EXHAUST_COMP, p=103350.0):
    return Stream("exhaust", comp, n, T, p)


def feedwater():
    return pump("pump", condensate(), 30.0e5, 0.75, ENV).outlets[0]


def test_pinch_is_met_and_stack_above_minimum_at_base_exhaust():
    n = air_flow_for_net_power(canaanland_inputs(), w_net_target_kw())
    gas = solve_gas_turbine(canaanland_inputs(n)).streams["exhaust"]
    sol = solve_hrsg(gas, feedwater())
    assert not sol.stack_clamped
    assert sol.pinch_actual == pytest.approx(15.0, abs=1e-6)
    assert sol.component.outlets[0].T >= 130.0 + 273.15
    assert closure_report([sol.component]).passes
    # Section duties sum to the gas-side enthalpy drop.
    drop = gas.H - sol.component.outlets[0].H
    assert sum(sol.sections_kW.values()) == pytest.approx(drop, rel=1e-10)
    assert sol.steam.T == pytest.approx(gas.T - 25.0, abs=1e-6)


def test_stack_clamp_is_flagged_and_pinch_exceeds_set_value():
    gas = exhaust()
    sol = solve_hrsg(gas, feedwater(), HRSGParams(stack_min=190.0 + 273.15))
    assert sol.stack_clamped
    assert sol.component.outlets[0].T == pytest.approx(190.0 + 273.15, abs=1e-8)
    assert sol.pinch_actual > 15.0
    assert any("clamped" in f for f in sol.flags)
    assert closure_report([sol.component]).passes


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(T=st.floats(650.0, 950.0), n=st.floats(0.05, 3.0))
def test_hrsg_properties(T, n):
    sol = solve_hrsg(exhaust(T=T, n=n), feedwater())
    assert sol.component.outlets[0].T >= 130.0 + 273.15 - 1e-9
    assert sol.pinch_actual >= 15.0 - 1e-6
    assert closure_report([sol.component]).passes
    assert abs(sol.component.mass_residual) < MASS_TOL_KG_S
