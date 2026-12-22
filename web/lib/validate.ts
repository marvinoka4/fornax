/** Small runtime checks so malformed artefacts fail with a clear message. */

export class ArtifactError extends Error {
  constructor(artifact: string, detail: string) {
    super(`Artefact ${artifact} is invalid: ${detail}`);
    this.name = "ArtifactError";
  }
}

export function isRecord(x: unknown): x is Record<string, unknown> {
  return typeof x === "object" && x !== null && !Array.isArray(x);
}

export function require(artifact: string, cond: boolean, detail: string): void {
  if (!cond) throw new ArtifactError(artifact, detail);
}

export function requireKeys(artifact: string, x: unknown, keys: string[], where = "root"): Record<string, unknown> {
  require(artifact, isRecord(x), `${where} is not an object`);
  const rec = x as Record<string, unknown>;
  for (const k of keys) require(artifact, k in rec, `${where} is missing "${k}"`);
  return rec;
}

export function requireFiniteNumbers(artifact: string, arr: unknown, where: string): void {
  require(artifact, Array.isArray(arr) && arr.length > 0, `${where} is not a non-empty array`);
  for (const v of arr as unknown[]) require(artifact, typeof v === "number" && Number.isFinite(v), `${where} has a non-finite value`);
}
