import { describe, expect, it } from "vitest";
import { formatKw, formatNumber, formatPercent, formatUsd, formatYears } from "@/lib/format";

describe("formatting", () => {
  it("uses British thousands separators and decimal point", () => {
    expect(formatNumber(1234567.891, 2)).toBe("1,234,567.89");
    expect(formatKw(2400)).toBe("2,400 kW");
    expect(formatPercent(25.674, 2)).toBe("25.67 %");
    expect(formatUsd(1107118.4)).toBe("USD 1,107,118");
  });

  it("reports no payback in words", () => {
    expect(formatYears(null)).toBe("No payback");
    expect(formatYears(3.35)).toBe("3.4 years");
  });

  it("never emits an en dash, em dash or minus sign character", () => {
    const out = [formatNumber(-12.5), formatUsd(-4000), formatPercent(-0.4)].join(" ");
    expect(out).not.toMatch(/[\u2013\u2014\u2212]/);
    expect(out).toContain("-");
  });
});
