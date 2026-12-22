import { blendedUsdPerGj, evaluate, type EconomicInputs, type Reference } from "./economics";
import { derating, evaluate as interpolatePlant, type OperatingPoint } from "./surrogate";
import { SCENARIO_KINDS, type ScenarioKind, type SurrogateFile } from "./types";

export interface SimInputs extends OperatingPoint {
  gas_usd_per_mmbtu: number;
  diesel_usd_per_l: number;
  diesel_hours_percent: number;
}

export interface SimRow {
  kind: ScenarioKind;
  W_net_kW: number;
  derating_percent: number;
  eta_thermal_percent: number;
  eta_exergy_percent: number;
  Q_cool_useful_kW: number;
  fuel_lhv_kW: number;
  co2_kg_per_mwh: number;
  levelised_fuel_cost_usd_per_mwh: number;
  annual_fuel_spend_usd: number;
  annual_diesel_litres: number;
}

export function defaultInputs(s: SurrogateFile, ref: Reference): SimInputs {
  return {
    ...s.base_point,
    gas_usd_per_mmbtu: ref.gas_usd_per_mmbtu.base,
    diesel_usd_per_l: ref.diesel_usd_per_litre.base,
    diesel_hours_percent: 0,
  };
}

/** Run every scenario at the given inputs from the exported grid and the economics port. */
export function simulate(s: SurrogateFile, ref: Reference, inp: SimInputs): SimRow[] {
  const econ: EconomicInputs = {
    gas_usd_per_mmbtu: inp.gas_usd_per_mmbtu,
    diesel_usd_per_l: inp.diesel_usd_per_l,
    diesel_hours_percent: inp.diesel_hours_percent,
    cooling_utilisation: ref.cooling_utilisation.default,
  };
  return SCENARIO_KINDS.map((kind) => {
    const p = interpolatePlant(s, kind, inp);
    const e = evaluate(p, econ, ref);
    return {
      kind,
      W_net_kW: p.W_net_kW,
      derating_percent: 100 * derating(s, kind, inp),
      eta_thermal_percent: p.eta_thermal_percent,
      eta_exergy_percent: p.eta_exergy_percent,
      Q_cool_useful_kW: p.Q_cool_useful_kW,
      fuel_lhv_kW: p.fuel_lhv_kW,
      co2_kg_per_mwh: e.co2_kg_per_mwh,
      levelised_fuel_cost_usd_per_mwh: e.levelised_fuel_cost_usd_per_mwh,
      annual_fuel_spend_usd: e.annual_fuel_spend_usd,
      annual_diesel_litres: e.annual_diesel_litres,
    };
  });
}

export { blendedUsdPerGj };
