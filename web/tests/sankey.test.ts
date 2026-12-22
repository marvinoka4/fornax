import { describe, expect, it } from "vitest";
import { buildGrassmann, layoutSankey } from "@/lib/sankey";
import { SCENARIO_KINDS, type ScenariosFile } from "@/lib/types";
import { readJson } from "./helpers";

const data = readJson<ScenariosFile>("scenarios.json");

describe("Grassmann flows", () => {
  for (const caseKey of ["30C", "38C"]) {
    for (const kind of SCENARIO_KINDS) {
      it(`conserves exergy for ${kind} at ${caseKey}`, () => {
        const g = buildGrassmann(data[caseKey].scenarios[kind]);
        const sum = g.flows.reduce((s, f) => s + f.value, 0);
        expect(Math.abs(sum - g.total)).toBeLessThan(1e-6 * g.total);
        for (const f of g.flows) expect(f.value).toBeGreaterThanOrEqual(0);
      });
    }
  }

  it("shows steam, cooling and product flows only where the plant has them", () => {
    const ids = (k: (typeof SCENARIO_KINDS)[number]) => buildGrassmann(data["38C"].scenarios[k]).flows.map((f) => f.id);
    expect(ids("OCGT")).not.toContain("steam");
    expect(ids("OCGT")).not.toContain("cooling");
    expect(ids("CCGT")).toContain("steam");
    expect(ids("CCHP")).toContain("cooling");
    expect(ids("CCHP")).toContain("cooling-product");
    expect(ids("CCGT")).not.toContain("cooling-product");
  });

  it("splits the OCGT exergy as in the engine balance", () => {
    const rec = data["30C"].scenarios.OCGT;
    const g = buildGrassmann(rec);
    const work = g.flows.find((f) => f.id === "work")!;
    expect(work.value).toBeCloseTo(rec.metrics.W_net_kW, 6);
    expect(100 * (work.value / g.total)).toBeCloseTo(rec.metrics.eta_exergy_percent, 6);
  });

  it("lays out ribbons that stack to the full source height", () => {
    const g = buildGrassmann(data["38C"].scenarios.CCGT);
    const rib = layoutSankey(g, 300, 8);
    const total = rib.reduce((s, r) => s + r.height, 0);
    expect(total).toBeCloseTo(300 - 8 * (g.flows.length - 1), 9);
    expect(rib[0].y0).toBe(0);
    expect(rib[rib.length - 1].y1 + rib[rib.length - 1].height).toBeCloseTo(300, 9);
  });
});

describe("label layout", () => {
  it("keeps labels apart and inside the box for every scenario", async () => {
    const { LABEL_SPACING } = await import("@/lib/sankey");
    for (const caseKey of ["30C", "38C"]) {
      for (const kind of SCENARIO_KINDS) {
        const rib = layoutSankey(buildGrassmann(data[caseKey].scenarios[kind]), 300, 8);
        for (let i = 1; i < rib.length; i++) expect(rib[i].labelY - rib[i - 1].labelY).toBeGreaterThanOrEqual(LABEL_SPACING - 1e-9);
        expect(rib[0].labelY).toBeGreaterThanOrEqual(LABEL_SPACING / 2 - 1e-9);
        expect(rib[rib.length - 1].labelY).toBeLessThanOrEqual(300 - LABEL_SPACING / 2 + 1e-9);
      }
    }
  });
});
