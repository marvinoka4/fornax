import type { ChecksumsFile } from "./types";

export async function sha256Hex(data: ArrayBuffer | Uint8Array): Promise<string> {
  const bytes = data instanceof Uint8Array ? data : new Uint8Array(data);
  const copy = new Uint8Array(bytes.byteLength);
  copy.set(bytes);
  const digest = await globalThis.crypto.subtle.digest("SHA-256", copy.buffer as ArrayBuffer);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

export interface ChecksumRow {
  name: string;
  expected: string;
  actual: string | null;
  bytes: number | null;
  match: boolean;
  error?: string;
}

export type BinaryFetcher = (url: string) => Promise<{ ok: boolean; status: number; arrayBuffer(): Promise<ArrayBuffer> }>;

/** Download every listed file and compare its SHA-256 with the manifest. */
export async function verifyChecksums(
  manifest: ChecksumsFile,
  base = "/data",
  fetcher: BinaryFetcher = (u) => fetch(u),
): Promise<ChecksumRow[]> {
  const names = Object.keys(manifest.files).sort();
  return Promise.all(
    names.map(async (name): Promise<ChecksumRow> => {
      const expected = manifest.files[name];
      try {
        const res = await fetcher(`${base}/${name}`);
        if (!res.ok) return { name, expected, actual: null, bytes: null, match: false, error: `HTTP ${res.status}` };
        const buf = await res.arrayBuffer();
        const actual = await sha256Hex(buf);
        return { name, expected, actual, bytes: buf.byteLength, match: actual === expected };
      } catch (e) {
        return { name, expected, actual: null, bytes: null, match: false, error: e instanceof Error ? e.message : String(e) };
      }
    }),
  );
}
