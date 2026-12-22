import { describe, expect, it } from "vitest";
import { analyseRoi, paybackCurve } from "@/lib/roi";
import type { EconomicInputs } from "@/lib/economics";
import type { EconomicsFile, ScenariosFile } from "@/lib/types";
import { readJson } from "./helpers";

const eco = readJson<EconomicsFile>("economics.json");
const scen = readJson<ScenariosFile>("scenarios.json");
const ref = eco.reference;
const e: EconomicInputs = {
  gas_usd_per_mmbtu: ref.gas_usd_per_mmbtu.base,
  diesel_usd_per_l: ref.diesel_usd_per_litre.base,
  diesel_hours_percent: 0,
  cooling_utilisation: ref.cooling_utilisation.default,
};

describe("ROI analysis", () => {
  it("defaults the cooling utilisation to 70 %", () => {
    expect(ref.cooling_utilisation).toEqual({ default: 0.7, min: 0, max: 1 });
  });

  it("reproduces the engine payback bands at the defaults", () => {
    for (const caseKey of ["30C", "38C"]) {
      const roi = analyseRoi(scen[caseKey], ref, e);
      for (const row of roi.rows) {
        const want = eco.cases[caseKey].retrofits[row.kind];
        expect(row.bands.payback_years_base).toBeCloseTo(want.payback_years_base as number, 9);
        expect(row.bands.annual_savings_usd).toBeCloseTo(want.annual_savings_usd, 3);
      }
    }
  });

  it("puts CCHP ahead of CCGT at 70 % and behind it at 30 % utilisation", () => {
    const at = (u: number) => analyseRoi(scen["38C"], ref, { ...e, cooling_utilisation: u });
    const p = (r: ReturnType<typeof at>, k: string) => r.rows.find((x) => x.kind === k)!.bands.payback_years_base!;
    expect(p(at(0.7), "CCHP")).toBeLessThan(p(at(0.7), "CCGT"));
    expect(p(at(0.3), "CCHP")).toBeGreaterThan(p(at(0.3), "CCGT"));
  });

  it("finds a crossover and the two paybacks agree there", () => {
    const x = analyseRoi(scen["38C"], ref, e).crossover.CCHP;
    expect(x.status).toBe("crossover within range");
    const at = analyseRoi(scen["38C"], ref, { ...e, cooling_utilisation: x.u_star! });
    const get = (k: string) => at.rows.find((r) => r.kind === k)!.bands.payback_years_base!;
    expect(get("CCHP")).toBeCloseTo(get("CCGT"), 9);
  });

  it("gives CCHP no payback with no cooling credit and keeps IAC ahead of plain CCHP", () => {
    const zero = analyseRoi(scen["38C"], ref, { ...e, cooling_utilisation: 0 });
    expect(zero.rows.find((r) => r.kind === "CCHP")!.bands.payback_years_base).toBeNull();
    expect(zero.rows.find((r) => r.kind === "CCHP+IAC")!.bands.payback_years_base).not.toBeNull();
  });

  it("builds a payback curve with no payback at zero utilisation for plain CCHP", () => {
    const curve = paybackCurve(scen["38C"], ref, e, 10);
    expect(curve.length).toBe(11);
    expect(curve[0].CCHP).toBeNull();
    expect(curve[10].CCHP).not.toBeNull();
    expect(curve.every((p) => p.CCGT === curve[0].CCGT)).toBe(true);
  });

  it("ranks savings with gas price", () => {
    const hi = analyseRoi(scen["38C"], ref, { ...e, gas_usd_per_mmbtu: 6 }).rows[0].bands.annual_savings_usd;
    const lo = analyseRoi(scen["38C"], ref, { ...e, gas_usd_per_mmbtu: 3.5 }).rows[0].bands.annual_savings_usd;
    expect(hi).toBeGreaterThan(lo);
  });
});
