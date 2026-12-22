// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { IAC_CAPEX_NOTE, RoiView } from "@/components/RoiView";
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

describe("RoiView", () => {
  it("shows the IAC CAPEX exclusion note on screen", async () => {
    render(<RoiView />);
    const note = await screen.findByTestId("iac-capex-note");
    expect(note.textContent).toBe(IAC_CAPEX_NOTE);
    expect(note.textContent).toMatch(/excluded from the CCHP \+ IAC payback band/);
  });

  it("starts at 70 % cooling utilisation with a slider from 0 to 100", async () => {
    render(<RoiView />);
    const s = (await screen.findByRole("slider", { name: /Cooling utilisation/ })) as HTMLInputElement;
    expect(s.min).toBe("0");
    expect(s.max).toBe("100");
    expect(s.value).toBe("70");
    expect(screen.getByText(/100 % is full continuous chiller demand/)).toBeTruthy();
  });

  it("moves the crossover verdict as utilisation changes", async () => {
    render(<RoiView />);
    const s = await screen.findByRole("slider", { name: /Cooling utilisation/ });
    expect((await screen.findByTestId("crossover-text")).textContent).toMatch(/CCHP pays back faster than CCGT/);
    fireEvent.change(s, { target: { value: "20" } });
    await waitFor(() => expect(screen.getByTestId("crossover-text").textContent).toMatch(/CCGT pays back faster than CCHP/));
    fireEvent.change(s, { target: { value: "0" } });
    await waitFor(() => expect(screen.getAllByText(/No payback/).length).toBeGreaterThan(0));
  });

  it("labels the inputs as parametric reference assumptions", async () => {
    render(<RoiView />);
    await screen.findByRole("form", { name: "ROI controls" });
    expect(screen.getByText(/parametric reference assumptions/)).toBeTruthy();
  });
});
