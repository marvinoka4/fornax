import { readFileSync } from "node:fs";
import path from "node:path";

export const DATA_DIR = path.resolve(__dirname, "..", "public", "data");

export function readText(name: string): string {
  return readFileSync(path.join(DATA_DIR, name), "utf-8");
}
export function readJson<T = unknown>(name: string): T {
  return JSON.parse(readText(name)) as T;
}
export function fsFetcher(overrides: Record<string, string> = {}) {
  return async (url: string) => {
    const name = url.replace(/^\/data\//, "");
    try {
      const text = name in overrides ? overrides[name] : readText(name);
      return { ok: true, status: 200, text: async () => text };
    } catch {
      return { ok: false, status: 404, text: async () => "" };
    }
  };
}
export function fsBinaryFetcher(overrides: Record<string, Uint8Array> = {}) {
  return async (url: string) => {
    const name = url.replace(/^\/data\//, "");
    try {
      const buf = name in overrides ? overrides[name] : readFileSync(path.join(DATA_DIR, name));
      const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength) as ArrayBuffer;
      return { ok: true, status: 200, arrayBuffer: async () => ab };
    } catch {
      return { ok: false, status: 404, arrayBuffer: async () => new ArrayBuffer(0) };
    }
  };
}
