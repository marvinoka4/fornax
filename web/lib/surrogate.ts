import type { ScenarioKind, SurrogateFile, SurrogateMetrics } from "./types";

export interface OperatingPoint {
  ambient_C: number;
  pressure_ratio: number;
  tit_C: number;
  load_factor: number;
}

export interface PlantPoint {
  W_net_kW: number;
  eta_thermal_percent: number;
  eta_exergy_percent: number;
  fuel_lhv_kW: number;
  Q_cool_useful_kW: number;
}

/** Index of the last grid value not above x, clamped to a valid cell. */
function cell(grid: number[], x: number): number {
  let lo = 0;
  let hi = grid.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (grid[mid] <= x) lo = mid;
    else hi = mid - 1;
  }
  return Math.min(Math.max(lo, 0), grid.length - 2);
}

/** Multilinear interpolation on a rectilinear grid with C-ordered flat values. */
export function interpolate(grids: number[][], flat: number[], point: number[]): number {
  const n = grids.length;
  const idx = new Array<number>(n);
  const frac = new Array<number>(n);
  for (let d = 0; d < n; d++) {
    const g = grids[d];
    const x = Math.min(Math.max(point[d], g[0]), g[g.length - 1]);
    const j = cell(g, x);
    idx[d] = j;
    frac[d] = (x - g[j]) / (g[j + 1] - g[j]);
  }
  let total = 0;
  for (let corner = 0; corner < 1 << n; corner++) {
    let w = 1;
    let flatIndex = 0;
    for (let d = 0; d < n; d++) {
      const c = (corner >> (n - 1 - d)) & 1;
      w *= c ? frac[d] : 1 - frac[d];
      flatIndex = flatIndex * grids[d].length + idx[d] + c;
    }
    if (w !== 0) total += w * flat[flatIndex];
  }
  return total;
}

function pointVector(s: SurrogateFile, p: OperatingPoint): number[] {
  return s.axis_order.map((name) => p[name as keyof OperatingPoint]);
}

function grids(s: SurrogateFile): number[][] {
  return s.axis_order.map((name) => s.axes[name]);
}

export function evaluate(s: SurrogateFile, kind: ScenarioKind, p: OperatingPoint): PlantPoint {
  const m: SurrogateMetrics = s.scenarios[kind];
  const g = grids(s);
  const v = pointVector(s, p);
  return {
    W_net_kW: interpolate(g, m.W_net_kW, v),
    eta_thermal_percent: interpolate(g, m.eta_thermal_percent, v),
    eta_exergy_percent: interpolate(g, m.eta_exergy_percent, v),
    fuel_lhv_kW: interpolate(g, m.fuel_lhv_kW, v),
    Q_cool_useful_kW: interpolate(g, m.Q_cool_useful_kW, v),
  };
}

/** Ambient at which the machine is rated (the Canaanland calibration ambient). */
export const RATED_AMBIENT_C = 30;

/** Power derating relative to the same machine at the rated ambient and full load, as a fraction. */
export function derating(s: SurrogateFile, kind: ScenarioKind, p: OperatingPoint): number {
  const rated = evaluate(s, kind, { ...p, ambient_C: RATED_AMBIENT_C, load_factor: 1 }).W_net_kW;
  const now = evaluate(s, kind, { ...p, load_factor: 1 }).W_net_kW;
  return 1 - now / rated;
}

export function bounds(s: SurrogateFile, name: keyof OperatingPoint): [number, number] {
  const g = s.axes[name];
  return [g[0], g[g.length - 1]];
}
