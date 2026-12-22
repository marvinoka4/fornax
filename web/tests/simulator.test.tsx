// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SimulatorView } from "@/components/SimulatorView";
import { clearArtifactCache } from "@/lib/data";
import { fsFetcher } from "./helpers";

beforeEach(() => {
  clearArtifactCache();
  vi.stubGlobal("fetch", (u: string) => fsFetcher()(u));
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const cell = (label: string, col: number) => {
  const row = screen.getByRole("row", { name: new RegExp(label) });
  return within(row).getAllByRole("cell")[col].textContent;
};

describe("SimulatorView", () => {
  it("renders the seven labelled sliders and updates live", async () => {
    render(<SimulatorView />);
    await screen.findByRole("form", { name: "Simulator controls" });
    const sliders = screen.getAllByRole("slider");
    expect(sliders.length).toBe(7);
    for (const name of ["Ambient temperature", "Compressor pressure ratio", "Turbine inlet temperature", "Load factor", "Natural gas price", "Diesel \\(AGO\\) price", "Diesel backup hours"]) {
      expect(screen.getByRole("slider", { name: new RegExp(name) })).toBeTruthy();
    }
    const before = cell("Net electricity \\(kW\\)", 0);
    fireEvent.change(screen.getByRole("slider", { name: /Ambient temperature/ }), { target: { value: "42" } });
    await waitFor(() => expect(cell("Net electricity \\(kW\\)", 0)).not.toBe(before));
    const spendBefore = cell("Annual fuel spend", 0);
    fireEvent.change(screen.getByRole("slider", { name: /Natural gas price/ }), { target: { value: "6" } });
    await waitFor(() => expect(cell("Annual fuel spend", 0)).not.toBe(spendBefore));
  });

  it("shows the interpolation error note and the assumption label", async () => {
    render(<SimulatorView />);
    await screen.findByRole("form", { name: "Simulator controls" });
    expect(screen.getByRole("note").textContent).toMatch(/Maximum interpolation error/);
    expect(screen.getByText(/parametric reference assumptions/)).toBeTruthy();
  });

  it("resets to the calibration point", async () => {
    render(<SimulatorView />);
    await screen.findByRole("form", { name: "Simulator controls" });
    const amb = screen.getByRole("slider", { name: /Ambient temperature/ }) as HTMLInputElement;
    fireEvent.change(amb, { target: { value: "40" } });
    fireEvent.click(screen.getByRole("button", { name: /Reset/ }));
    await waitFor(() => expect(amb.value).toBe("30"));
  });
});
