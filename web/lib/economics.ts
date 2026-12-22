import type { EconomicsFile, PaybackBands } from "./types";

export type Reference = EconomicsFile["reference"];

export interface PlantEnergy {
  W_net_kW: number;
  fuel_lhv_kW: number;
  Q_cool_useful_kW: number;
}

export interface EconomicInputs {
  gas_usd_per_mmbtu: number;
  diesel_usd_per_l: number;
  diesel_hours_percent: number;
  cooling_utilisation: number;
  operating_hours?: number;
}

const hours = (e: EconomicInputs, ref: Reference) => e.operating_hours ?? ref.operating_hours_per_year;

export function gasUsdPerGj(usdPerMmbtu: number, ref: Reference): number {
  return usdPerMmbtu / ref.gj_per_mmbtu;
}
export function dieselUsdPerGj(usdPerLitre: number, ref: Reference): number {
  return usdPerLitre / (ref.diesel_lhv_MJ_per_litre / 1000);
}
export function blendedUsdPerGj(e: EconomicInputs, ref: Reference): number {
  const d = e.diesel_hours_percent / 100;
  return (1 - d) * gasUsdPerGj(e.gas_usd_per_mmbtu, ref) + d * dieselUsdPerGj(e.diesel_usd_per_l, ref);
}
export function blendedCo2KgPerGj(e: EconomicInputs, ref: Reference): number {
  const d = e.diesel_hours_percent / 100;
  return (1 - d) * ref.co2_kg_per_GJ_gas + d * ref.co2_kg_per_GJ_diesel;
}

export interface Evaluation {
  heat_rate_GJ_per_MWh: number;
  fuel_cost_usd_per_gj: number;
  levelised_fuel_cost_usd_per_mwh: number;
  annual_electricity_MWh: number;
  annual_fuel_GJ: number;
  annual_fuel_spend_usd: number;
  annual_diesel_litres: number;
  co2_kg_per_mwh: number;
  annual_co2_tonnes: number;
  displaced_electricity_kW: number;
}

export function evaluate(plant: PlantEnergy, e: EconomicInputs, ref: Reference): Evaluation {
  const h = hours(e, ref);
  const heatRate = (3.6 * plant.fuel_lhv_kW) / plant.W_net_kW;
  const cost = blendedUsdPerGj(e, ref);
  const annualMwh = (plant.W_net_kW / 1000) * h;
  const fuelGj = plant.fuel_lhv_kW * h * 3.6e-3;
  const d = e.diesel_hours_percent / 100;
  const co2Kg = fuelGj * blendedCo2KgPerGj(e, ref);
  return {
    heat_rate_GJ_per_MWh: heatRate,
    fuel_cost_usd_per_gj: cost,
    levelised_fuel_cost_usd_per_mwh: heatRate * cost,
    annual_electricity_MWh: annualMwh,
    annual_fuel_GJ: fuelGj,
    annual_fuel_spend_usd: fuelGj * cost,
    annual_diesel_litres: (fuelGj * d * 1000) / ref.diesel_lhv_MJ_per_litre,
    co2_kg_per_mwh: co2Kg / annualMwh,
    annual_co2_tonnes: co2Kg / 1000,
    displaced_electricity_kW: (plant.Q_cool_useful_kW * e.cooling_utilisation) / ref.electric_chiller_cop,
  };
}

export function equivalentOutputKw(plant: PlantEnergy, utilisation: number, ref: Reference): number {
  return plant.W_net_kW + (plant.Q_cool_useful_kW * utilisation) / ref.electric_chiller_cop;
}

export function annualSavingsUsd(baseline: PlantEnergy, retrofit: PlantEnergy, e: EconomicInputs, ref: Reference): number {
  const baseLcof = evaluate(baseline, e, ref).levelised_fuel_cost_usd_per_mwh;
  const equivalentMwh = (equivalentOutputKw(retrofit, e.cooling_utilisation, ref) / 1000) * hours(e, ref);
  return equivalentMwh * baseLcof - evaluate(retrofit, e, ref).annual_fuel_spend_usd;
}

/** Savings below this are floating-point noise and count as no payback. */
export const MIN_SAVINGS_USD = 1;
const payback = (capex: number, savings: number): number | null => (savings > MIN_SAVINGS_USD ? capex / savings : null);

export function retrofitCase(
  baseline: PlantEnergy,
  retrofit: PlantEnergy,
  e: EconomicInputs,
  capexLow: number,
  capexHigh: number,
  ref: Reference,
): PaybackBands {
  const hi: EconomicInputs = { ...e, gas_usd_per_mmbtu: ref.gas_usd_per_mmbtu.high, diesel_usd_per_l: ref.diesel_usd_per_litre.high };
  const lo: EconomicInputs = { ...e, gas_usd_per_mmbtu: ref.gas_usd_per_mmbtu.low, diesel_usd_per_l: ref.diesel_usd_per_litre.low };
  const sBase = annualSavingsUsd(baseline, retrofit, e, ref);
  const sHi = annualSavingsUsd(baseline, retrofit, hi, ref);
  const sLo = annualSavingsUsd(baseline, retrofit, lo, ref);
  const mid = 0.5 * (capexLow + capexHigh);
  return {
    annual_savings_usd: sBase,
    annual_savings_low_prices_usd: sLo,
    annual_savings_high_prices_usd: sHi,
    capex_low_usd: capexLow,
    capex_base_usd: mid,
    capex_high_usd: capexHigh,
    payback_years_best: payback(capexLow, sHi),
    payback_years_base: payback(mid, sBase),
    payback_years_worst: payback(capexHigh, sLo),
  };
}

export interface Crossover {
  u_star: number | null;
  status: string;
  savings_at_0: number;
  savings_at_1: number;
}

/** Cooling utilisation at which the CCHP base payback equals the CCGT base payback. */
export function coolingUtilisationCrossover(
  baseline: PlantEnergy,
  ccgt: PlantEnergy,
  cchp: PlantEnergy,
  e: EconomicInputs,
  ccgtCapex: [number, number],
  cchpCapex: [number, number],
  ref: Reference,
): Crossover {
  const sCcgt = annualSavingsUsd(baseline, ccgt, e, ref);
  const s0 = annualSavingsUsd(baseline, cchp, { ...e, cooling_utilisation: 0 }, ref);
  const s1 = annualSavingsUsd(baseline, cchp, { ...e, cooling_utilisation: 1 }, ref);
  const ratio = (0.5 * (cchpCapex[0] + cchpCapex[1])) / (0.5 * (ccgtCapex[0] + ccgtCapex[1]));
  const needed = sCcgt * ratio;
  if (sCcgt <= 0) return { u_star: null, status: "CCGT has no payback", savings_at_0: s0, savings_at_1: s1 };
  if (s1 <= s0) return { u_star: null, status: "cooling adds no savings", savings_at_0: s0, savings_at_1: s1 };
  const u = (needed - s0) / (s1 - s0);
  if (u <= 0) return { u_star: null, status: "CCHP pays back faster at every utilisation", savings_at_0: s0, savings_at_1: s1 };
  if (u > 1) return { u_star: null, status: "CCGT pays back faster at every utilisation", savings_at_0: s0, savings_at_1: s1 };
  return { u_star: u, status: "crossover within range", savings_at_0: s0, savings_at_1: s1 };
}
