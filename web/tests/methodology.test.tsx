// @vitest-environment jsdom
import { readFileSync } from "node:fs";
import path from "node:path";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MethodologyView } from "@/components/MethodologyView";
import { clearArtifactCache } from "@/lib/data";
import { DATA_DIR } from "./helpers";

function stubFetch(overrides: Record<string, Uint8Array> = {}) {
  vi.stubGlobal("fetch", async (url: string) => {
    const name = url.replace(/^\/data\//, "");
    try {
      const buf = name in overrides ? overrides[name] : readFileSync(path.join(DATA_DIR, name));
      const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength) as ArrayBuffer;
      return { ok: true, status: 200, text: async () => new TextDecoder().decode(buf), arrayBuffer: async () => ab };
    } catch {
      return { ok: false, status: 404, text: async () => "", arrayBuffer: async () => new ArrayBuffer(0) };
    }
  });
}

beforeEach(() => clearArtifactCache());
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("MethodologyView", () => {
  it("verifies every checksum live and reports success", async () => {
    stubFetch();
    render(<MethodologyView />);
    await waitFor(() => expect(screen.getByText(/All \d+ files match their recorded SHA-256 digests/)).toBeTruthy(), { timeout: 5000 });
    const table = screen.getByRole("table", { name: /SHA-256 digest/ });
    const matches = within(table).getAllByText("Match");
    expect(matches.length).toBeGreaterThanOrEqual(15);
    expect(within(table).queryByText("Mismatch")).toBeNull();
  });

  it("shows a clear mismatch when a published file is altered", async () => {
    stubFetch({ "sweeps.json": new TextEncoder().encode("{}") });
    render(<MethodologyView />);
    const alert = await screen.findByRole("alert", {}, { timeout: 5000 });
    expect(alert.textContent).toMatch(/Checksum mismatch in 1 file: sweeps\.json/);
    expect(screen.getByText("Mismatch")).toBeTruthy();
  });

  it("shows closure residuals with their limits and a passing status", async () => {
    stubFetch();
    render(<MethodologyView />);
    const table = await screen.findByRole("table", { name: /Worst-case residuals/ });
    expect(within(table).getAllByText("Pass").length).toBe(4);
    expect(table.textContent).toMatch(/limit 1e\+0?-?9|limit 1\.?e-9/i);
    expect(screen.getByText(/operating points checked/).textContent).toMatch(/152/);
  });

  it("lists the five errata with their statuses, E1 engine verified", async () => {
    stubFetch();
    render(<MethodologyView />);
    await screen.findByText(/Thesis errata audit/);
    await screen.findByText(/E1\. /);
    for (const id of ["E1", "E2", "E3", "E4", "E5"]) expect(screen.getByText(new RegExp(`${id}\\. `))).toBeTruthy();
    const statuses = Array.from(document.querySelectorAll("[data-status]")).map((n) => n.getAttribute("data-status"));
    expect(statuses).toEqual(["engine-verified", "author-supplied", "author-supplied", "author-supplied", "author-supplied"]);
    expect(screen.getByText(/94\.11/)).toBeTruthy();
    expect(screen.getByText(/-9,423,044 kJ\/h on the turbine/)).toBeTruthy();
  });

  it("reports the surrogate error and uses no en or em dashes", async () => {
    stubFetch();
    const { container } = render(<MethodologyView />);
    await screen.findByText(/Maximum error/);
    await screen.findByText(/E5\. /);
    expect(container.textContent).not.toMatch(/[\u2013\u2014]/);
  });
});
