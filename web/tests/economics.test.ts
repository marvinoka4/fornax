import { describe, expect, it } from "vitest";
import {
  annualSavingsUsd,
  coolingUtilisationCrossover,
  evaluate,
  retrofitCase,
  type EconomicInputs,
  type PlantEnergy,
} from "@/lib/economics";
import { SCENARIO_KINDS, type EconomicsFile, type ScenariosFile } from "@/lib/types";
import { readJson } from "./helpers";

const eco = readJson<EconomicsFile>("economics.json");
const scen = readJson<ScenariosFile>("scenarios.json");
const ref = eco.reference;

const plant = (caseKey: string, kind: (typeof SCENARIO_KINDS)[number]): PlantEnergy => {
  const m = scen[caseKey].scenarios[kind].metrics;
  return { W_net_kW: m.W_net_kW, fuel_lhv_kW: m.fuel_lhv_kW, Q_cool_useful_kW: m.Q_cool_useful_kW };
};
const close = (a: number, b: number, rel = 1e-9) => expect(Math.abs(a - b)).toBeLessThanOrEqual(rel * Math.max(1, Math.abs(b)));
const CAPEX: Record<string, [number, number]> = {
  CCGT: [ref.capex_usd.ccgt_hrsg_and_steam_turbine.low, ref.capex_usd.ccgt_hrsg_and_steam_turbine.high],
  CCHP: [ref.capex_usd.cchp_absorption_chiller.low, ref.capex_usd.cchp_absorption_chiller.high],
  "CCHP+IAC": [ref.capex_usd.cchp_absorption_chiller.low, ref.capex_usd.cchp_absorption_chiller.high],
};

describe("economics port agrees with the Python module", () => {
  for (const caseKey of ["30C", "38C"]) {
    const c = eco.cases[caseKey];
    it(`evaluates every test vector at ${caseKey}`, () => {
      expect(c.vectors.length).toBe(3);
      for (const v of c.vectors) {
        for (const kind of SCENARIO_KINDS) {
          const got = evaluate(plant(caseKey, kind), v.inputs, ref);
          const want = v.scenarios[kind];
          for (const k of Object.keys(want) as (keyof typeof want)[]) {
            if (typeof want[k] === "number") close(got[k], want[k]);
          }
        }
      }
    });

    it(`reproduces savings and payback for every test vector at ${caseKey}`, () => {
      for (const v of c.vectors) {
        for (const kind of ["CCGT", "CCHP", "CCHP+IAC"]) {
          const band = retrofitCase(plant(caseKey, "OCGT"), plant(caseKey, kind as never), v.inputs, CAPEX[kind][0], CAPEX[kind][1], ref);
          close(band.annual_savings_usd, v.retrofits[kind].annual_savings_usd);
          const want = v.retrofits[kind].payback_years_base;
          if (want === null) expect(band.payback_years_base).toBeNull();
          else close(band.payback_years_base as number, want);
        }
      }
    });

    it(`reproduces the default payback bands at ${caseKey}`, () => {
      const e: EconomicInputs = {
        gas_usd_per_mmbtu: ref.gas_usd_per_mmbtu.base,
        diesel_usd_per_l: ref.diesel_usd_per_litre.base,
        diesel_hours_percent: 0,
        cooling_utilisation: ref.cooling_utilisation.default,
      };
      for (const kind of ["CCGT", "CCHP", "CCHP+IAC"]) {
        const got = retrofitCase(plant(caseKey, "OCGT"), plant(caseKey, kind as never), e, CAPEX[kind][0], CAPEX[kind][1], ref);
        const want = c.retrofits[kind];
        for (const k of ["annual_savings_usd", "payback_years_best", "payback_years_base", "payback_years_worst"] as const) {
          const w = want[k];
          if (w === null) expect(got[k]).toBeNull();
          else close(got[k] as number, w);
        }
      }
    });

    it(`reproduces the cooling utilisation crossover at ${caseKey}`, () => {
      const e: EconomicInputs = {
        gas_usd_per_mmbtu: ref.gas_usd_per_mmbtu.base,
        diesel_usd_per_l: ref.diesel_usd_per_litre.base,
        diesel_hours_percent: 0,
        cooling_utilisation: ref.cooling_utilisation.default,
      };
      for (const kind of ["CCHP", "CCHP+IAC"] as const) {
        const got = coolingUtilisationCrossover(plant(caseKey, "OCGT"), plant(caseKey, "CCGT"), plant(caseKey, kind), e, CAPEX.CCGT, CAPEX[kind], ref);
        const want = c.crossover[kind];
        expect(got.status).toBe(want.status);
        close(got.u_star as number, want.u_star as number);
      }
    });
  }
});

describe("economics behaviour", () => {
  const e: EconomicInputs = { gas_usd_per_mmbtu: 4.5, diesel_usd_per_l: 1.0, diesel_hours_percent: 0, cooling_utilisation: 0.7 };

  it("matches the hand calculation for a 25 % efficient 1 MW plant", () => {
    const r = evaluate({ W_net_kW: 1000, fuel_lhv_kW: 4000, Q_cool_useful_kW: 0 }, e, ref);
    expect(r.heat_rate_GJ_per_MWh).toBeCloseTo(14.4, 12);
    expect(r.levelised_fuel_cost_usd_per_mwh).toBeCloseTo(61.42, 2);
    expect(r.co2_kg_per_mwh).toBeCloseTo(789.8, 0);
  });

  it("raises CO2 intensity with diesel hours and reports litres", () => {
    const p = { W_net_kW: 1000, fuel_lhv_kW: 4000, Q_cool_useful_kW: 0 };
    const gas = evaluate(p, e, ref);
    const mixed = evaluate(p, { ...e, diesel_hours_percent: 10 }, ref);
    expect(mixed.co2_kg_per_mwh).toBeGreaterThan(gas.co2_kg_per_mwh);
    expect(mixed.annual_diesel_litres).toBeCloseTo((10080 * 1000) / ref.diesel_lhv_MJ_per_litre, 6);
  });

  it("scales cooling savings linearly with utilisation and gives no payback when savings vanish", () => {
    const base = { W_net_kW: 1000, fuel_lhv_kW: 4000, Q_cool_useful_kW: 0 };
    const cchp = { W_net_kW: 1000, fuel_lhv_kW: 4000, Q_cool_useful_kW: 3500 };
    const s1 = annualSavingsUsd(base, cchp, { ...e, cooling_utilisation: 1 }, ref);
    expect(annualSavingsUsd(base, cchp, { ...e, cooling_utilisation: 0.7 }, ref)).toBeCloseTo(0.7 * s1, 6);
    const none = retrofitCase(base, cchp, { ...e, cooling_utilisation: 0 }, 9e5, 1.4e6, ref);
    expect(none.payback_years_base).toBeNull();
  });
});
