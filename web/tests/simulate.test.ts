import { describe, expect, it } from "vitest";
import { defaultInputs, simulate, type SimInputs } from "@/lib/simulate";
import type { EconomicsFile, ScenariosFile, SurrogateFile } from "@/lib/types";
import { readJson } from "./helpers";

const s = readJson<SurrogateFile>("surrogate_grid.json");
const eco = readJson<EconomicsFile>("economics.json");
const scen = readJson<ScenariosFile>("scenarios.json");
const ref = eco.reference;
const base = defaultInputs(s, ref);
const row = (inp: SimInputs, kind: string) => simulate(s, ref, inp).find((r) => r.kind === kind)!;

describe("simulator defaults", () => {
  it("start at the calibration operating point with reference prices", () => {
    expect(base.ambient_C).toBe(30);
    expect(base.pressure_ratio).toBe(10.2);
    expect(base.tit_C).toBe(1050);
    expect(base.load_factor).toBe(1);
    expect(base.gas_usd_per_mmbtu).toBe(4.5);
    expect(base.diesel_usd_per_l).toBe(1.0);
    expect(base.diesel_hours_percent).toBe(0);
  });

  it("agree with the engine base case within the published interpolation error", () => {
    const limit = s.error.limit_percent / 100;
    for (const kind of ["OCGT", "CCGT", "CCHP", "CCHP+IAC"] as const) {
      const eng = scen["30C"].scenarios[kind].metrics;
      const r = row(base, kind);
      expect(Math.abs(r.W_net_kW / eng.W_net_kW - 1)).toBeLessThan(limit);
      expect(Math.abs(r.eta_thermal_percent / eng.eta_thermal_percent - 1)).toBeLessThan(limit);
      expect(Math.abs(r.eta_exergy_percent / eng.eta_exergy_percent - 1)).toBeLessThan(limit);
    }
  });

  it("show zero derating at the rated ambient", () => {
    for (const r of simulate(s, ref, base)) expect(Math.abs(r.derating_percent)).toBeLessThan(1e-9);
  });
});

describe("every slider moves the outputs", () => {
  it("ambient temperature derates power and raises the derating figure", () => {
    const hot = row({ ...base, ambient_C: 42 }, "OCGT");
    const cool = row(base, "OCGT");
    expect(hot.W_net_kW).toBeLessThan(cool.W_net_kW);
    expect(hot.derating_percent).toBeGreaterThan(5);
    expect(hot.co2_kg_per_mwh).toBeGreaterThan(cool.co2_kg_per_mwh);
  });

  it("turbine inlet temperature raises power and efficiency", () => {
    const lo = row({ ...base, tit_C: 950 }, "CCGT");
    const hi = row({ ...base, tit_C: 1200 }, "CCGT");
    expect(hi.W_net_kW).toBeGreaterThan(lo.W_net_kW);
    expect(hi.eta_thermal_percent).toBeGreaterThan(lo.eta_thermal_percent);
  });

  it("pressure ratio changes efficiency", () => {
    expect(row({ ...base, pressure_ratio: 16 }, "OCGT").eta_thermal_percent).toBeGreaterThan(row({ ...base, pressure_ratio: 7 }, "OCGT").eta_thermal_percent);
  });

  it("load factor lowers power and efficiency", () => {
    const part = row({ ...base, load_factor: 0.6 }, "OCGT");
    const full = row(base, "OCGT");
    expect(part.W_net_kW).toBeLessThan(0.7 * full.W_net_kW);
    expect(part.eta_thermal_percent).toBeLessThan(full.eta_thermal_percent);
  });

  it("gas price raises fuel spend and levelised cost in proportion", () => {
    const a = row(base, "OCGT");
    const b = row({ ...base, gas_usd_per_mmbtu: 6 }, "OCGT");
    expect(b.annual_fuel_spend_usd / a.annual_fuel_spend_usd).toBeCloseTo(6 / 4.5, 9);
    expect(b.levelised_fuel_cost_usd_per_mwh).toBeGreaterThan(a.levelised_fuel_cost_usd_per_mwh);
  });

  it("diesel hours raise spend, CO2 and diesel litres; diesel price matters only with diesel hours", () => {
    const gas = row(base, "OCGT");
    const mix = row({ ...base, diesel_hours_percent: 25 }, "OCGT");
    expect(mix.annual_fuel_spend_usd).toBeGreaterThan(gas.annual_fuel_spend_usd);
    expect(mix.co2_kg_per_mwh).toBeGreaterThan(gas.co2_kg_per_mwh);
    expect(mix.annual_diesel_litres).toBeGreaterThan(0);
    expect(row({ ...base, diesel_usd_per_l: 1.15 }, "OCGT").annual_fuel_spend_usd).toBeCloseTo(gas.annual_fuel_spend_usd, 6);
    expect(row({ ...base, diesel_hours_percent: 25, diesel_usd_per_l: 1.15 }, "OCGT").annual_fuel_spend_usd).toBeGreaterThan(mix.annual_fuel_spend_usd);
  });

  it("inlet air cooling flattens the ambient response", () => {
    const hot = row({ ...base, ambient_C: 42 }, "CCHP+IAC");
    expect(Math.abs(hot.derating_percent)).toBeLessThan(2);
    expect(row({ ...base, ambient_C: 42 }, "CCHP").derating_percent).toBeGreaterThan(5);
  });
});
