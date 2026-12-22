// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { GrassmannDiagram } from "@/components/GrassmannDiagram";
import { buildGrassmann } from "@/lib/sankey";
import type { ScenariosFile } from "@/lib/types";
import { readJson } from "./helpers";

afterEach(cleanup);
const data = readJson<ScenariosFile>("scenarios.json");

describe("GrassmannDiagram", () => {
  it("renders one ribbon per flow with an accessible description and a table", () => {
    const g = buildGrassmann(data["38C"].scenarios.CCHP);
    const { container } = render(<GrassmannDiagram title="CCHP" data={g} />);
    expect(container.querySelectorAll("svg path").length).toBe(g.flows.length);
    const svg = screen.getByRole("img");
    expect(svg.getAttribute("aria-label")).toMatch(/Grassmann diagram for CCHP/);
    expect(svg.getAttribute("aria-label")).toMatch(/Net electricity/);
    const rows = within(screen.getByRole("table", { hidden: true })).getAllByRole("row", { hidden: true });
    expect(rows.length).toBe(g.flows.length + 1);
  });

  it("uses no en dash or em dash in visible text", () => {
    const g = buildGrassmann(data["30C"].scenarios.OCGT);
    const { container } = render(<GrassmannDiagram title="OCGT" data={g} />);
    expect(container.textContent).not.toMatch(/[\u2013\u2014]/);
  });
});
