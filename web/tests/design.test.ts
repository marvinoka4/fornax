import { describe, expect, it } from "vitest";
import { contrast, palette } from "@/lib/palette";

describe("design tokens", () => {
  it("uses the specified palette", () => {
    expect(palette.bg).toBe("#070b16");
    expect(palette.card).toBe("#0d1424");
    expect(palette.accent).toBe("#6fb4ff");
  });

  it("meets WCAG AA contrast for body text on both surfaces", () => {
    for (const surface of [palette.bg, palette.card]) {
      expect(contrast(palette.ink, surface)).toBeGreaterThanOrEqual(4.5);
      expect(contrast(palette.muted, surface)).toBeGreaterThanOrEqual(4.5);
      expect(contrast(palette.accent, surface)).toBeGreaterThanOrEqual(4.5);
    }
  });
});
