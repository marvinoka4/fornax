import { describe, expect, it } from "vitest";
import { bounds, derating, evaluate, interpolate } from "@/lib/surrogate";
import { SCENARIO_KINDS, type SurrogateFile } from "@/lib/types";
import { readJson } from "./helpers";

const s = readJson<SurrogateFile>("surrogate_grid.json");
const grids = s.axis_order.map((n) => s.axes[n]);

describe("grid interpolation", () => {
  it("reproduces a linear function exactly", () => {
    const g = [[0, 1, 3], [0, 2], [0, 1, 2], [0, 1]];
    const f = (a: number, b: number, c: number, d: number) => 1 + 2 * a - 3 * b + 0.5 * c + 4 * d;
    const flat: number[] = [];
    for (const a of g[0]) for (const b of g[1]) for (const c of g[2]) for (const d of g[3]) flat.push(f(a, b, c, d));
    for (const p of [[0.4, 1.3, 1.7, 0.2], [2.9, 0.1, 0, 1], [1, 2, 2, 0]]) {
      expect(interpolate(g, flat, p)).toBeCloseTo(f(p[0], p[1], p[2], p[3]), 12);
    }
  });

  it("clamps outside the grid", () => {
    const g = [[0, 1], [0, 1], [0, 1], [0, 1]];
    const flat = Array.from({ length: 16 }, (_, i) => i);
    expect(interpolate(g, flat, [-5, -5, -5, -5])).toBe(0);
    expect(interpolate(g, flat, [9, 9, 9, 9])).toBe(15);
  });

  it("matches the engine exactly at grid nodes", () => {
    const [a, p, t, l] = grids;
    const flatIndex = (i: number, j: number, k: number, m: number) => ((i * p.length + j) * t.length + k) * l.length + m;
    for (const kind of SCENARIO_KINDS) {
      const got = evaluate(s, kind, { ambient_C: a[2], pressure_ratio: p[5], tit_C: t[1], load_factor: l[3] });
      expect(got.W_net_kW).toBeCloseTo(s.scenarios[kind].W_net_kW[flatIndex(2, 5, 1, 3)], 9);
    }
  });
});

describe("agreement with the Python interpolation and engine", () => {
  it("reproduces the Python interpolation at the exported reference points", () => {
    expect(s.reference_points.length).toBe(8);
    for (const r of s.reference_points) {
      const [ambient_C, pressure_ratio, tit_C, load_factor] = r.point;
      for (const kind of SCENARIO_KINDS) {
        const got = evaluate(s, kind, { ambient_C, pressure_ratio, tit_C, load_factor });
        for (const m of ["W_net_kW", "eta_thermal_percent", "eta_exergy_percent", "fuel_lhv_kW", "Q_cool_useful_kW"] as const) {
          const want = r.interpolated[kind][m];
          expect(Math.abs(got[m] - want)).toBeLessThanOrEqual(1e-9 * Math.max(1, Math.abs(want)));
        }
      }
    }
  });

  it("stays within the 0.5 % limit against the engine at those points", () => {
    let worst = 0;
    for (const r of s.reference_points) {
      const [ambient_C, pressure_ratio, tit_C, load_factor] = r.point;
      for (const kind of SCENARIO_KINDS) {
        const got = evaluate(s, kind, { ambient_C, pressure_ratio, tit_C, load_factor });
        for (const m of ["W_net_kW", "eta_thermal_percent", "eta_exergy_percent"] as const) {
          worst = Math.max(worst, (100 * Math.abs(got[m] - r.engine[kind][m])) / Math.abs(r.engine[kind][m]));
        }
      }
    }
    expect(worst).toBeLessThanOrEqual(s.error.limit_percent);
  });

  it("publishes a measured maximum error within the limit", () => {
    expect(s.error.limit_percent).toBe(0.5);
    expect(s.error.max_percent).toBeLessThanOrEqual(0.5);
    expect(s.error.passes).toBe(true);
    expect(s.error.test_points).toBe(200);
  });
});

describe("derating", () => {
  const base = { pressure_ratio: 10.2, tit_C: 1050, load_factor: 1 };
  it("is zero at the rated ambient and grows with ambient temperature", () => {
    expect(derating(s, "OCGT", { ...base, ambient_C: 30 })).toBeCloseTo(0, 12);
    const d = [20, 30, 36, 42].map((ambient_C) => derating(s, "OCGT", { ...base, ambient_C }));
    expect(d[0]).toBeLessThan(0);
    expect(d[2]).toBeGreaterThan(0);
    expect(d[3]).toBeGreaterThan(d[2]);
  });

  it("is close to zero with inlet air cooling", () => {
    expect(Math.abs(derating(s, "CCHP+IAC", { ...base, ambient_C: 42 }))).toBeLessThan(0.02);
  });

  it("reports slider bounds from the grid", () => {
    expect(bounds(s, "ambient_C")).toEqual([20, 42]);
    expect(bounds(s, "pressure_ratio")).toEqual([6, 18]);
    expect(bounds(s, "tit_C")).toEqual([950, 1200]);
    expect(bounds(s, "load_factor")).toEqual([0.5, 1]);
  });
});
