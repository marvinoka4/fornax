"""Exergoeconomic module: levelised fuel cost, annual spend, retrofit savings,
simple payback bands and CO2 intensity.

All inputs are floats so the formulae port directly to the web client. Gas
energy is priced on an LHV basis. Diesel (AGO) is priced per litre and
converted with its LHV. Dual-fuel operation on diesel is assumed to give the
same output and efficiency as gas.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pipeline.fluids import LHV_CH4_KJ_PER_KG

_RAW = json.loads(
    (Path(__file__).parent / "data" / "economics_reference.json").read_text(encoding="utf-8")
)

LABEL = _RAW["label"]
GJ_PER_MMBTU = _RAW["unit_conversions"]["btu_it_in_joules"]["value"] * 1.0e6 / 1.0e9
OPERATING_HOURS = _RAW["operating_hours_per_year"]["value"]
GAS_PRICE = _RAW["natural_gas"]["price_usd_per_mmbtu"]
DIESEL_PRICE = _RAW["diesel_ago"]["price_usd_per_litre"]
DIESEL_LHV_MJ_PER_L = _RAW["diesel_ago"]["lhv_mj_per_litre"]["value"]
CO2_KG_PER_KG_CH4 = _RAW["natural_gas"]["co2_kg_per_kg_ch4"]["value"]
CO2_KG_PER_L_DIESEL = _RAW["diesel_ago"]["co2_kg_per_litre"]["value"]
CAPEX = _RAW["capex_usd"]
ELECTRIC_CHILLER_COP = _RAW["electric_chiller_reference_cop"]["value"]

# Emission factors per unit of fuel energy, kg CO2 per GJ (LHV).
CO2_KG_PER_GJ_GAS = CO2_KG_PER_KG_CH4 / (LHV_CH4_KJ_PER_KG / 1.0e6)
CO2_KG_PER_GJ_DIESEL = CO2_KG_PER_L_DIESEL / (DIESEL_LHV_MJ_PER_L / 1.0e3)

KWH_PER_GJ = 1.0e6 / 3.6e3 / 1.0e3  # 1 GJ = 277.78 kWh


@dataclass(frozen=True)
class PlantEnergy:
    """Plant outputs needed by the economics, all in kW."""

    W_net_kW: float
    fuel_lhv_kW: float
    Q_cool_useful_kW: float = 0.0


@dataclass(frozen=True)
class EconomicInputs:
    gas_usd_per_mmbtu: float = GAS_PRICE["base"]
    diesel_usd_per_l: float = DIESEL_PRICE["base"]
    diesel_hours_percent: float = 0.0
    operating_hours: float = OPERATING_HOURS

    def __post_init__(self) -> None:
        if not 0.0 <= self.diesel_hours_percent <= 100.0:
            raise ValueError("diesel hours percent must be in [0, 100]")


def gas_usd_per_gj(usd_per_mmbtu: float) -> float:
    return usd_per_mmbtu / GJ_PER_MMBTU


def diesel_usd_per_gj(usd_per_litre: float) -> float:
    return usd_per_litre / (DIESEL_LHV_MJ_PER_L / 1.0e3)


def blended_usd_per_gj(e: EconomicInputs) -> float:
    d = e.diesel_hours_percent / 100.0
    return (1.0 - d) * gas_usd_per_gj(e.gas_usd_per_mmbtu) + d * diesel_usd_per_gj(e.diesel_usd_per_l)


def blended_co2_kg_per_gj(e: EconomicInputs) -> float:
    d = e.diesel_hours_percent / 100.0
    return (1.0 - d) * CO2_KG_PER_GJ_GAS + d * CO2_KG_PER_GJ_DIESEL


def evaluate(plant: PlantEnergy, e: EconomicInputs = EconomicInputs()) -> dict:
    """Fuel cost, annual spend and CO2 for one plant."""
    heat_rate = 3.6 * plant.fuel_lhv_kW / plant.W_net_kW  # GJ of fuel per MWh electricity
    cost = blended_usd_per_gj(e)
    annual_mwh = plant.W_net_kW / 1000.0 * e.operating_hours
    fuel_gj = plant.fuel_lhv_kW * e.operating_hours * 3.6e-3
    d = e.diesel_hours_percent / 100.0
    co2_kg = fuel_gj * blended_co2_kg_per_gj(e)
    return {
        "label": LABEL,
        "heat_rate_GJ_per_MWh": heat_rate,
        "fuel_cost_usd_per_gj": cost,
        "levelised_fuel_cost_usd_per_mwh": heat_rate * cost,
        "annual_electricity_MWh": annual_mwh,
        "annual_fuel_GJ": fuel_gj,
        "annual_fuel_spend_usd": fuel_gj * cost,
        "annual_diesel_litres": fuel_gj * d * 1.0e3 / DIESEL_LHV_MJ_PER_L,
        "co2_kg_per_mwh": co2_kg / annual_mwh,
        "annual_co2_tonnes": co2_kg / 1.0e3,
        "displaced_electricity_kW": plant.Q_cool_useful_kW / ELECTRIC_CHILLER_COP,
    }


def equivalent_output_kw(plant: PlantEnergy) -> float:
    """Electricity plus the electricity displaced by useful cooling, kW."""
    return plant.W_net_kW + plant.Q_cool_useful_kW / ELECTRIC_CHILLER_COP


def annual_savings_usd(
    baseline: PlantEnergy, retrofit: PlantEnergy, e: EconomicInputs
) -> float:
    """Fuel cost of producing the retrofit's equivalent output in the baseline
    plant, minus the retrofit plant's actual fuel spend."""
    base_lcof = evaluate(baseline, e)["levelised_fuel_cost_usd_per_mwh"]
    equivalent_mwh = equivalent_output_kw(retrofit) / 1000.0 * e.operating_hours
    return equivalent_mwh * base_lcof - evaluate(retrofit, e)["annual_fuel_spend_usd"]


def _payback(capex: float, savings: float) -> float | None:
    return capex / savings if savings > 0.0 else None


def retrofit_case(
    baseline: PlantEnergy,
    retrofit: PlantEnergy,
    e: EconomicInputs,
    capex_low: float,
    capex_high: float,
) -> dict:
    """Savings and simple payback bands against the baseline plant.

    Best band: lowest CAPEX with the highest fuel prices in the sensitivity
    ranges. Worst band: highest CAPEX with the lowest prices. Base: CAPEX
    midpoint at the prices in e. A payback of None means no payback.
    """
    hi = EconomicInputs(GAS_PRICE["high"], DIESEL_PRICE["high"], e.diesel_hours_percent, e.operating_hours)
    lo = EconomicInputs(GAS_PRICE["low"], DIESEL_PRICE["low"], e.diesel_hours_percent, e.operating_hours)
    s_base = annual_savings_usd(baseline, retrofit, e)
    s_hi = annual_savings_usd(baseline, retrofit, hi)
    s_lo = annual_savings_usd(baseline, retrofit, lo)
    capex_mid = 0.5 * (capex_low + capex_high)
    return {
        "label": LABEL,
        "annual_savings_usd": s_base,
        "annual_savings_low_prices_usd": s_lo,
        "annual_savings_high_prices_usd": s_hi,
        "capex_low_usd": capex_low,
        "capex_base_usd": capex_mid,
        "capex_high_usd": capex_high,
        "payback_years_best": _payback(capex_low, s_hi),
        "payback_years_base": _payback(capex_mid, s_base),
        "payback_years_worst": _payback(capex_high, s_lo),
        "retrofit": evaluate(retrofit, e),
        "baseline": evaluate(baseline, e),
    }
