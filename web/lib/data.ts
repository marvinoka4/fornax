import { SCENARIO_KINDS, type ArtifactMap } from "./types";
import { ArtifactError, require, requireFiniteNumbers, requireKeys, isRecord } from "./validate";

export const DATA_BASE = "/data";

export const ARTIFACT_FILES: Record<keyof ArtifactMap, string> = {
  calibration: "calibration.json",
  scenarios: "scenarios.json",
  sweeps: "sweeps.json",
  economics: "economics.json",
  verification: "verification.json",
  surrogate: "surrogate_grid.json",
  checksums: "checksums.json",
  errata: "errata.json",
  assumptions: "assumptions.json",
};

type Validator<K extends keyof ArtifactMap> = (x: unknown) => ArtifactMap[K];

function scenarioKeys(name: string, x: unknown, where: string): void {
  const rec = requireKeys(name, x, [...SCENARIO_KINDS], where);
  for (const k of SCENARIO_KINDS) require(name, isRecord(rec[k]), `${where}.${k} is not an object`);
}

export const validators: { [K in keyof ArtifactMap]: Validator<K> } = {
  calibration(x) {
    requireKeys("calibration", x, ["solution", "efficiencies_percent", "targets_percent", "deviations_percentage_points", "closure", "components"]);
    return x as ArtifactMap["calibration"];
  },
  scenarios(x) {
    const rec = requireKeys("scenarios", x, ["30C", "38C"]);
    for (const [key, c] of Object.entries(rec)) {
      const cs = requireKeys("scenarios", c, ["ambient_C", "scenarios"], key);
      scenarioKeys("scenarios", cs.scenarios, `${key}.scenarios`);
      for (const k of SCENARIO_KINDS) {
        const s = requireKeys("scenarios", (cs.scenarios as Record<string, unknown>)[k], ["metrics", "exergy_balance_kW", "components"], `${key}.${k}`);
        requireKeys("scenarios", s.metrics, ["W_net_kW", "eta_thermal_percent", "fuel_lhv_kW"], `${key}.${k}.metrics`);
      }
    }
    return x as ArtifactMap["scenarios"];
  },
  sweeps(x) {
    const rec = requireKeys("sweeps", x, ["ambient_C", "pressure_ratio", "tit_C"]);
    for (const [k, rows] of Object.entries(rec)) require("sweeps", Array.isArray(rows) && rows.length > 0, `${k} is empty`);
    return x as ArtifactMap["sweeps"];
  },
  economics(x) {
    const rec = requireKeys("economics", x, ["label", "reference", "cases"]);
    const ref = requireKeys("economics", rec.reference, ["gas_usd_per_mmbtu", "diesel_usd_per_litre", "capex_usd", "cooling_utilisation"], "reference");
    require("economics", isRecord(ref.capex_usd), "capex_usd is not an object");
    const cases = requireKeys("economics", rec.cases, ["30C", "38C"], "cases");
    for (const [k, c] of Object.entries(cases)) requireKeys("economics", c, ["scenarios", "retrofits", "crossover", "vectors"], `cases.${k}`);
    return x as ArtifactMap["economics"];
  },
  verification(x) {
    const rec = requireKeys("verification", x, ["limits", "per_scenario", "total_points_checked", "all_gates_pass"]);
    scenarioKeys("verification", rec.per_scenario, "per_scenario");
    return x as ArtifactMap["verification"];
  },
  surrogate(x) {
    const rec = requireKeys("surrogate", x, ["axis_order", "axes", "scenarios", "error"]);
    const order = rec.axis_order as string[];
    require("surrogate", Array.isArray(order) && order.length === 4, "axis_order must list four axes");
    const axes = rec.axes as Record<string, number[]>;
    let nodes = 1;
    for (const a of order) {
      requireFiniteNumbers("surrogate", axes[a], `axes.${a}`);
      nodes *= axes[a].length;
    }
    scenarioKeys("surrogate", rec.scenarios, "scenarios");
    for (const k of SCENARIO_KINDS) {
      const m = (rec.scenarios as Record<string, Record<string, number[]>>)[k];
      for (const metric of ["W_net_kW", "eta_thermal_percent", "eta_exergy_percent", "fuel_lhv_kW", "Q_cool_useful_kW"]) {
        require("surrogate", Array.isArray(m[metric]) && m[metric].length === nodes, `${k}.${metric} does not match the grid size`);
      }
    }
    requireKeys("surrogate", rec.error, ["max_percent", "limit_percent", "passes"], "error");
    return x as ArtifactMap["surrogate"];
  },
  checksums(x) {
    const rec = requireKeys("checksums", x, ["algorithm", "files"]);
    require("checksums", rec.algorithm === "sha256", "algorithm must be sha256");
    require("checksums", isRecord(rec.files), "files is not an object");
    for (const [name, digest] of Object.entries(rec.files as Record<string, unknown>)) {
      require("checksums", typeof digest === "string" && /^[0-9a-f]{64}$/.test(digest), `bad digest for ${name}`);
    }
    return x as ArtifactMap["checksums"];
  },
  errata(x) {
    const rec = requireKeys("errata", x, ["entries"]);
    require("errata", Array.isArray(rec.entries) && rec.entries.length > 0, "entries is empty");
    for (const e of rec.entries as unknown[]) {
      const entry = requireKeys("errata", e, ["id", "title", "finding", "source", "status"], "entry");
      require("errata", ["author-supplied", "engine-verified", "deviates"].includes(entry.status as string), `bad status on ${entry.id}`);
    }
    return x as ArtifactMap["errata"];
  },
  assumptions(x) {
    const rec = requireKeys("assumptions", x, ["assumptions"]);
    require("assumptions", isRecord(rec.assumptions), "assumptions is not an object");
    return x as ArtifactMap["assumptions"];
  },
};

export type Fetcher = (url: string) => Promise<{ ok: boolean; status: number; text(): Promise<string> }>;

const cache = new Map<string, Promise<unknown>>();

/** Fetch, parse and validate one artefact. Results are cached per name. */
export function loadArtifact<K extends keyof ArtifactMap>(
  key: K,
  fetcher: Fetcher = (u) => fetch(u),
  base: string = DATA_BASE,
): Promise<ArtifactMap[K]> {
  const cacheKey = `${base}/${ARTIFACT_FILES[key]}`;
  const hit = cache.get(cacheKey);
  if (hit) return hit as Promise<ArtifactMap[K]>;
  const p = (async () => {
    const res = await fetcher(cacheKey);
    if (!res.ok) throw new ArtifactError(key, `could not load ${cacheKey} (HTTP ${res.status})`);
    let parsed: unknown;
    try {
      parsed = JSON.parse(await res.text());
    } catch {
      throw new ArtifactError(key, "the file is not valid JSON");
    }
    return validators[key](parsed);
  })();
  p.catch(() => cache.delete(cacheKey));
  cache.set(cacheKey, p);
  return p;
}

export function clearArtifactCache(): void {
  cache.clear();
}
