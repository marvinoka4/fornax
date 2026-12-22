import type { ScenarioRecord } from "./types";

export type FlowKind = "useful" | "destroyed" | "lost";

export interface Flow {
  id: string;
  label: string;
  kind: FlowKind;
  value: number; // kW
}

export interface Grassmann {
  total: number; // kW of exergy input
  flows: Flow[];
}

/** Destruction groups for the plant components. */
export const GROUPS: { id: string; label: string; members: string[] }[] = [
  { id: "combustion", label: "Combustion", members: ["combustor"] },
  { id: "machinery", label: "Compression and expansion", members: ["air compressor", "fuel compressor", "gas turbine"] },
  {
    id: "conversion",
    label: "Electrical and mechanical conversion",
    members: ["fuel compressor motor", "mechanical and generator", "steam turbine generator", "feed pump motor"],
  },
  { id: "steam", label: "Steam cycle", members: ["HRSG", "steam turbine", "condenser", "feed pump"] },
  { id: "cooling", label: "Cooling plant", members: ["inlet air cooler", "absorption chiller"] },
];

/**
 * Build the Grassmann flows of a scenario from its exergy balance.
 * Input = fuel + air. Output = useful work and cooling + destruction + stack loss.
 */
export function buildGrassmann(rec: ScenarioRecord): Grassmann {
  const b = rec.exergy_balance_kW;
  const total = b.fuel_physical + b.fuel_chemical + b.air;
  const flows: Flow[] = [{ id: "work", label: "Net electricity", kind: "useful", value: b.useful_work }];
  if (b.useful_cooling > 0) flows.push({ id: "cooling-product", label: "Useful cooling", kind: "useful", value: b.useful_cooling });

  const byName = new Map(rec.components.map((c) => [c.component, c.irreversibility_kW]));
  for (const g of GROUPS) {
    const value = g.members.reduce((s, m) => s + (byName.get(m) ?? 0), 0);
    const present = g.members.some((m) => byName.has(m));
    if (present) flows.push({ id: g.id, label: g.label, kind: "destroyed", value });
  }
  const loss = b.loss_stack_physical + b.loss_stack_chemical + b.loss_other;
  flows.push({ id: "loss", label: "Stack and exhaust loss", kind: "lost", value: loss });
  return { total, flows };
}

export interface Ribbon {
  flow: Flow;
  y0: number; // top at source
  y1: number; // top at target
  height: number;
  labelY: number; // vertical centre of the label, spaced so labels never overlap
}

/** Smallest vertical distance between label centres. */
export const LABEL_SPACING = 30;

/** Lay out a single-source Sankey in a box. Returns ribbons and target node tops. */
export function layoutSankey(g: Grassmann, height: number, gap: number): Ribbon[] {
  const n = g.flows.length;
  const usable = height - gap * (n - 1);
  const scale = usable / g.total;
  let sourceCursor = 0;
  let targetCursor = 0;
  const ribbons = g.flows.map((flow) => {
    const h = Math.max(flow.value * scale, 0);
    const r: Ribbon = { flow, y0: sourceCursor, y1: targetCursor, height: h, labelY: targetCursor + h / 2 };
    sourceCursor += h;
    targetCursor += h + gap;
    return r;
  });
  // Push labels down where they would collide, then back up if the last one leaves the box.
  const half = LABEL_SPACING / 2;
  for (let i = 0; i < ribbons.length; i++) {
    const min = i === 0 ? half : ribbons[i - 1].labelY + LABEL_SPACING;
    ribbons[i].labelY = Math.max(ribbons[i].labelY, min);
  }
  for (let i = ribbons.length - 1; i >= 0; i--) {
    const max = i === ribbons.length - 1 ? height - half : ribbons[i + 1].labelY - LABEL_SPACING;
    ribbons[i].labelY = Math.min(ribbons[i].labelY, max);
  }
  return ribbons;
}
