import { describe, expect, it } from "vitest";
import { sha256Hex, verifyChecksums } from "@/lib/checksum";
import type { ChecksumsFile } from "@/lib/types";
import { fsBinaryFetcher, readJson } from "./helpers";

describe("sha256", () => {
  it("matches the FIPS 180 test vectors", async () => {
    const enc = new TextEncoder();
    expect(await sha256Hex(enc.encode("abc"))).toBe("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    expect(await sha256Hex(enc.encode(""))).toBe("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
  });
});

describe("artefact checksum verification", () => {
  const manifest = readJson<ChecksumsFile>("checksums.json");

  it("matches every published file", async () => {
    const rows = await verifyChecksums(manifest, "/data", fsBinaryFetcher());
    expect(rows.length).toBe(Object.keys(manifest.files).length);
    for (const r of rows) expect(r.match, r.name).toBe(true);
  });

  it("flags a tampered file as a mismatch", async () => {
    const tampered = new TextEncoder().encode("{}");
    const rows = await verifyChecksums(manifest, "/data", fsBinaryFetcher({ "economics.json": tampered }));
    const bad = rows.filter((r) => !r.match);
    expect(bad.map((r) => r.name)).toEqual(["economics.json"]);
    expect(bad[0].actual).not.toBe(bad[0].expected);
  });

  it("flags a missing file with its HTTP status", async () => {
    const m: ChecksumsFile = { algorithm: "sha256", files: { "nothing.json": "0".repeat(64) } };
    const rows = await verifyChecksums(m, "/data", fsBinaryFetcher());
    expect(rows[0].match).toBe(false);
    expect(rows[0].error).toBe("HTTP 404");
  });
});
