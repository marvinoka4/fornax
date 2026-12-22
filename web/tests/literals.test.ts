import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

/**
 * The views must show values read from the artefacts, not typed numbers.
 * Numbers with units are not allowed in the view source, apart from quoted
 * owner definitions listed below.
 */
const VIEWS = ["OverviewView", "SimulatorView", "RoiView", "GrassmannDiagram", "PaybackRange"];
const UNIT = /\b\d[\d,.]*\s?(kW|MW|MWh|%|USD|kg\/s|kg\/MWh|years|GJ|MMBtu)/g;
const ALLOWED = ["100 % is full continuous chiller demand"];

describe("no hard-coded results in the views", () => {
  for (const name of VIEWS) {
    it(`${name} contains no typed quantities`, () => {
      const src = readFileSync(path.resolve(__dirname, "..", "components", `${name}.tsx`), "utf-8");
      let text = src.replace(/(width|height)="100%"/g, "");
      for (const a of ALLOWED) text = text.split(a).join("");
      const hits = text.match(UNIT) ?? [];
      expect(hits, `${name}: ${hits.join(", ")}`).toEqual([]);
    });
  }
});
