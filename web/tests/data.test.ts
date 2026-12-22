import { beforeEach, describe, expect, it } from "vitest";
import { ARTIFACT_FILES, clearArtifactCache, loadArtifact, validators } from "@/lib/data";
import { ArtifactError } from "@/lib/validate";
import { SCENARIO_KINDS, type ArtifactMap } from "@/lib/types";
import { fsFetcher, readJson } from "./helpers";

beforeEach(() => clearArtifactCache());

describe("artefact loading", () => {
  it.each(Object.keys(ARTIFACT_FILES) as (keyof ArtifactMap)[])("loads and validates %s", async (key) => {
    const data = await loadArtifact(key, fsFetcher());
    expect(data).toBeTruthy();
  });

  it("caches repeated loads", async () => {
    let calls = 0;
    const f = fsFetcher();
    const counting = async (u: string) => (calls++, f(u));
    await loadArtifact("verification", counting);
    await loadArtifact("verification", counting);
    expect(calls).toBe(1);
  });

  it("reports a missing file clearly", async () => {
    await expect(loadArtifact("errata", async () => ({ ok: false, status: 404, text: async () => "" }))).rejects.toThrow(/HTTP 404/);
  });

  it("reports invalid JSON clearly", async () => {
    await expect(loadArtifact("errata", fsFetcher({ "errata.json": "{not json" }))).rejects.toThrow(/not valid JSON/);
  });

  it("rejects malformed structure with the missing key named", async () => {
    const bad = JSON.stringify({ limits: {}, per_scenario: { OCGT: {} }, total_points_checked: 1, all_gates_pass: true });
    await expect(loadArtifact("verification", fsFetcher({ "verification.json": bad }))).rejects.toThrow(ArtifactError);
    await expect(loadArtifact("verification", fsFetcher({ "verification.json": bad }))).rejects.toThrow(/CCGT/);
  });

  it("rejects a surrogate whose grid size does not match its axes", () => {
    const s = readJson<ArtifactMap["surrogate"]>("surrogate_grid.json");
    s.scenarios.OCGT.W_net_kW = s.scenarios.OCGT.W_net_kW.slice(1);
    expect(() => validators.surrogate(s)).toThrow(/grid size/);
  });

  it("rejects a malformed checksum digest", () => {
    expect(() => validators.checksums({ algorithm: "sha256", files: { "a.json": "xyz" } })).toThrow(/bad digest/);
  });

  it("finds every scenario in the reference cases", () => {
    const s = readJson<ArtifactMap["scenarios"]>("scenarios.json");
    for (const c of Object.values(s)) for (const k of SCENARIO_KINDS) expect(c.scenarios[k].metrics.W_net_kW).toBeGreaterThan(0);
  });
});
