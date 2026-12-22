import {
  coolingUtilisationCrossover,
  evaluate,
  retrofitCase,
  type Crossover,
  type EconomicInputs,
  type Evaluation,
  type PlantEnergy,
  type Reference,
} from "./economics";
import type { PaybackBands, ReferenceCase } from "./types";

export type RetrofitKind = "CCGT" | "CCHP" | "CCHP+IAC";
export const RETROFIT_KINDS: RetrofitKind[] = ["CCGT", "CCHP", "CCHP+IAC"];

export interface RetrofitRow {
  kind: RetrofitKind;
  plant: PlantEnergy;
  bands: PaybackBands;
  evaluation: Evaluation;
}

export interface Roi {
  baseline: Evaluation;
  rows: RetrofitRow[];
  crossover: Record<"CCHP" | "CCHP+IAC", Crossover>;
}

export function capexBand(kind: RetrofitKind, ref: Reference): [number, number] {
  const b = kind === "CCGT" ? ref.capex_usd.ccgt_hrsg_and_steam_turbine : ref.capex_usd.cchp_absorption_chiller;
  return [b.low, b.high];
}

export function plantEnergy(c: ReferenceCase, kind: keyof ReferenceCase["scenarios"]): PlantEnergy {
  const m = c.scenarios[kind].metrics;
  return { W_net_kW: m.W_net_kW, fuel_lhv_kW: m.fuel_lhv_kW, Q_cool_useful_kW: m.Q_cool_useful_kW };
}

/** Retrofit economics against the OCGT baseline of one reference case. */
export function analyseRoi(c: ReferenceCase, ref: Reference, e: EconomicInputs): Roi {
  const base = plantEnergy(c, "OCGT");
  const rows = RETROFIT_KINDS.map((kind): RetrofitRow => {
    const plant = plantEnergy(c, kind);
    const [lo, hi] = capexBand(kind, ref);
    return { kind, plant, bands: retrofitCase(base, plant, e, lo, hi, ref), evaluation: evaluate(plant, e, ref) };
  });
  const ccgt = plantEnergy(c, "CCGT");
  const cross = (k: "CCHP" | "CCHP+IAC") =>
    coolingUtilisationCrossover(base, ccgt, plantEnergy(c, k), e, capexBand("CCGT", ref), capexBand(k, ref), ref);
  return { baseline: evaluate(base, e, ref), rows, crossover: { CCHP: cross("CCHP"), "CCHP+IAC": cross("CCHP+IAC") } };
}

export interface CurvePoint {
  utilisation_percent: number;
  CCGT: number | null;
  CCHP: number | null;
  "CCHP+IAC": number | null;
}

/** Base payback of each retrofit across the cooling utilisation range. Values above the cap are null. */
export function paybackCurve(c: ReferenceCase, ref: Reference, e: EconomicInputs, steps = 20, capYears?: number): CurvePoint[] {
  const out: CurvePoint[] = [];
  const cap = capYears ?? Number.POSITIVE_INFINITY;
  for (let i = 0; i <= steps; i++) {
    const u = i / steps;
    const roi = analyseRoi(c, ref, { ...e, cooling_utilisation: u });
    const pick = (k: RetrofitKind) => {
      const v = roi.rows.find((r) => r.kind === k)!.bands.payback_years_base;
      return v !== null && v <= cap ? v : null;
    };
    out.push({ utilisation_percent: 100 * u, CCGT: pick("CCGT"), CCHP: pick("CCHP"), "CCHP+IAC": pick("CCHP+IAC") });
  }
  return out;
}
