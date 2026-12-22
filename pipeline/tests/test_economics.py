"""Exergoeconomics: hand-calculated cases, unit conversions, payback bands."""

import pytest

from pipeline.economics import (
    CAPEX,
    CO2_KG_PER_GJ_DIESEL,
    CO2_KG_PER_GJ_GAS,
    DIESEL_PRICE,
    GAS_PRICE,
    GJ_PER_MMBTU,
    LABEL,
    OPERATING_HOURS,
    COOLING_UTILISATION_DEFAULT,
    EconomicInputs,
    PlantEnergy,
    cooling_utilisation_crossover,
    annual_savings_usd,
    blended_usd_per_gj,
    diesel_usd_per_gj,
    evaluate,
    gas_usd_per_gj,
    retrofit_case,
)
from pipeline.fluids import MOLAR_MASS

PLANT = PlantEnergy(W_net_kW=1000.0, fuel_lhv_kW=4000.0)  # 25 % efficient


def test_reference_values_are_the_supplied_ones():
    assert OPERATING_HOURS == 7000.0
    assert (GAS_PRICE["base"], GAS_PRICE["low"], GAS_PRICE["high"]) == (4.5, 3.5, 6.0)
    assert (DIESEL_PRICE["base"], DIESEL_PRICE["low"], DIESEL_PRICE["high"]) == (1.0, 0.9, 1.15)
    assert (CAPEX["cchp_absorption_chiller"]["low"], CAPEX["cchp_absorption_chiller"]["high"]) == (9.0e5, 1.4e6)
    assert (CAPEX["ccgt_hrsg_and_steam_turbine"]["low"], CAPEX["ccgt_hrsg_and_steam_turbine"]["high"]) == (1.8e6, 2.5e6)
    assert LABEL == "parametric reference assumption"


def test_mmbtu_conversion():
    # 1 MMBtu (IT) = 1,055.05585262 MJ = 1.05505585262 GJ.
    assert GJ_PER_MMBTU == pytest.approx(1.05505585262, rel=1e-12)
    # Hand calculation: 4.50 / 1.05505585262 = 4.2652 USD/GJ.
    assert gas_usd_per_gj(4.5) == pytest.approx(4.2652, abs=5e-4)


def test_diesel_conversion():
    # 1.00 USD/L over 35.8 MJ/L = 27.933 USD/GJ.
    assert diesel_usd_per_gj(1.0) == pytest.approx(27.933, abs=5e-4)


def test_emission_factors_reproduce_the_supplied_values():
    assert CO2_KG_PER_GJ_GAS == pytest.approx(54.85, abs=0.01)
    assert CO2_KG_PER_GJ_DIESEL == pytest.approx(74.86, abs=0.01)


def test_methane_factor_agrees_with_stoichiometry():
    stoich = MOLAR_MASS["CO2"] / MOLAR_MASS["CH4"]
    assert 2.743 == pytest.approx(stoich, rel=3e-4)


def test_levelised_cost_hand_calculation():
    """Heat rate 3.6 / 0.25 = 14.4 GJ/MWh. LCOF = 14.4 x 4.2652 = 61.42 USD/MWh.
    Annual: 1 MW x 7,000 h = 7,000 MWh, spend = 7,000 x 61.42 = 429,9xx USD.
    CO2: 14.4 GJ/MWh x 54.85 kg/GJ = 789.8 kg/MWh."""
    r = evaluate(PLANT)
    assert r["heat_rate_GJ_per_MWh"] == pytest.approx(14.4)
    assert r["levelised_fuel_cost_usd_per_mwh"] == pytest.approx(61.42, abs=0.01)
    assert r["annual_electricity_MWh"] == pytest.approx(7000.0)
    assert r["annual_fuel_spend_usd"] == pytest.approx(429_940.0, rel=2e-4)
    assert r["co2_kg_per_mwh"] == pytest.approx(789.8, abs=0.2)
    assert r["annual_diesel_litres"] == 0.0


def test_diesel_blend_hand_calculation():
    """10 % of hours on diesel: 0.9 x 4.2652 + 0.1 x 27.933 = 6.6325 USD/GJ."""
    e = EconomicInputs(diesel_hours_percent=10.0)
    assert blended_usd_per_gj(e) == pytest.approx(6.6325, abs=2e-3)
    r = evaluate(PLANT, e)
    assert r["levelised_fuel_cost_usd_per_mwh"] == pytest.approx(14.4 * 6.6325, abs=0.05)
    # Diesel energy 10 % of 100,800 GJ = 10,080 GJ = 281,564 L at 35.8 MJ/L.
    assert r["annual_diesel_litres"] == pytest.approx(10080.0 * 1000.0 / 35.8, rel=1e-6)
    # Higher CO2 intensity than gas alone.
    assert r["co2_kg_per_mwh"] > evaluate(PLANT)["co2_kg_per_mwh"]


def test_savings_and_payback_hand_calculation():
    """Retrofit: same fuel, 1,500 kW output (efficiency 37.5 %).
    Baseline LCOF = 61.42 USD/MWh. Equivalent output 1.5 MW x 7,000 h = 10,500 MWh
    would cost 10,500 x 61.42 = 644,9xx USD in the baseline plant.
    Retrofit spend = 429,9xx USD. Savings = 214,9xx USD per year.
    Base payback at CAPEX midpoint 1,000,000 = 4.65 years."""
    retrofit = PlantEnergy(1500.0, 4000.0)
    e = EconomicInputs()
    s = annual_savings_usd(PLANT, retrofit, e)
    assert s == pytest.approx(214_970.0, rel=5e-4)
    r = retrofit_case(PLANT, retrofit, e, 800_000.0, 1_200_000.0)
    assert r["payback_years_base"] == pytest.approx(1_000_000.0 / s, rel=1e-12)
    assert r["payback_years_base"] == pytest.approx(4.65, abs=0.01)
    # Bands are ordered: best <= base <= worst.
    assert r["payback_years_best"] < r["payback_years_base"] < r["payback_years_worst"]
    assert r["annual_savings_high_prices_usd"] > s > r["annual_savings_low_prices_usd"]


def test_no_payback_when_retrofit_saves_nothing():
    worse = PlantEnergy(900.0, 4000.0)
    r = retrofit_case(PLANT, worse, EconomicInputs(), 1.0e6, 2.0e6)
    assert r["annual_savings_usd"] < 0.0
    assert r["payback_years_base"] is None
    assert r["payback_years_best"] is None and r["payback_years_worst"] is None


def test_cooling_is_valued_as_displaced_electricity_scaled_by_utilisation():
    with_cooling = PlantEnergy(1000.0, 4000.0, Q_cool_useful_kW=3500.0)
    full = EconomicInputs(cooling_utilisation=1.0)
    # 3,500 kW cooling / COP 3.5 = 1,000 kW of displaced electricity at full utilisation.
    assert evaluate(with_cooling, full)["displaced_electricity_kW"] == pytest.approx(1000.0)
    assert annual_savings_usd(PLANT, with_cooling, full) == pytest.approx(
        1000.0 / 1000.0 * 7000.0 * evaluate(PLANT)["levelised_fuel_cost_usd_per_mwh"], rel=1e-12
    )
    seventy = EconomicInputs()
    assert COOLING_UTILISATION_DEFAULT == 0.7
    assert evaluate(with_cooling, seventy)["displaced_electricity_kW"] == pytest.approx(700.0)
    assert annual_savings_usd(PLANT, with_cooling, seventy) == pytest.approx(
        0.7 * annual_savings_usd(PLANT, with_cooling, full), rel=1e-12
    )
    zero = EconomicInputs(cooling_utilisation=0.0)
    assert annual_savings_usd(PLANT, with_cooling, zero) == pytest.approx(0.0, abs=1e-6)


def test_crossover_hand_calculation():
    """CCGT: 1,500 kW from the same fuel, savings 214,970 USD/yr, CAPEX 2.0M (midpoint).
    CCHP: same electricity as baseline, 3,500 kW cooling, savings = u x 429,940 USD/yr
    (1 MW of displaced electricity x 7,000 h x 61.42 USD/MWh), CAPEX 1.0M (midpoint).
    Equal paybacks need S_cchp = 214,970 x 1.0 / 2.0 = 107,485, so u* = 107,485 / 429,940 = 0.25."""
    ccgt = PlantEnergy(1500.0, 4000.0)
    cchp = PlantEnergy(1000.0, 4000.0, Q_cool_useful_kW=3500.0)
    r = cooling_utilisation_crossover(PLANT, ccgt, cchp, EconomicInputs(), (1.8e6, 2.2e6), (0.8e6, 1.2e6))
    assert r["u_star"] == pytest.approx(0.25, abs=0.002)
    assert r["status"] == "crossover within range"
    # At the crossover the two base paybacks are equal.
    e = EconomicInputs(cooling_utilisation=r["u_star"])
    p_cchp = retrofit_case(PLANT, cchp, e, 0.8e6, 1.2e6)["payback_years_base"]
    p_ccgt = retrofit_case(PLANT, ccgt, e, 1.8e6, 2.2e6)["payback_years_base"]
    assert p_cchp == pytest.approx(p_ccgt, rel=1e-9)


def test_crossover_outside_range_is_reported():
    ccgt = PlantEnergy(1500.0, 4000.0)
    weak = PlantEnergy(1000.0, 4000.0, Q_cool_useful_kW=100.0)
    r = cooling_utilisation_crossover(PLANT, ccgt, weak, EconomicInputs(), (1.8e6, 2.2e6), (0.8e6, 1.2e6))
    assert r["u_star"] is None and "CCGT" in r["status"]
    strong = PlantEnergy(1000.0, 4000.0, Q_cool_useful_kW=30000.0)
    r = cooling_utilisation_crossover(PLANT, ccgt, strong, EconomicInputs(), (1.8e6, 2.2e6), (0.8e6, 1.2e6))
    assert 0.0 < r["u_star"] < 0.05
    # An IAC-like plant that already out-saves the CCGT with no cooling credit.
    gain = PlantEnergy(1700.0, 4000.0, Q_cool_useful_kW=1000.0)
    r = cooling_utilisation_crossover(PLANT, ccgt, gain, EconomicInputs(), (1.8e6, 2.2e6), (0.8e6, 1.2e6))
    assert r["u_star"] is None and "CCHP" in r["status"]


def test_numerical_noise_savings_give_no_payback():
    same_output = PlantEnergy(1000.0, 4000.0, Q_cool_useful_kW=3500.0)
    r = retrofit_case(PLANT, same_output, EconomicInputs(cooling_utilisation=0.0), 1.0e6, 2.0e6)
    assert abs(r["annual_savings_usd"]) < 1.0
    assert r["payback_years_base"] is None


def test_invalid_diesel_share_rejected():
    with pytest.raises(ValueError):
        EconomicInputs(diesel_hours_percent=120.0)
