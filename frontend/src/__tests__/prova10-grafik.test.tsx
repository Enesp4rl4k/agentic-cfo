/**
 * Prova 10 bulgu 2: the cash chart on a phone: all 13 weeks inside the picture (no hidden right half, no scrolling needed)
 * and axis numbers in the plain form used elsewhere ("500.000"), never "500 B" / "1 Mn".
 */
import React from "react";
import { render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tr } from "@/lib/i18n/messages/tr";
import { RadarCurve } from "@/components/radar/RadarCurve";
import { buildCurve, CURVE_LEFT, CURVE_WIDTH, CURVE_WIDTH_NARROW } from "@/components/radar/curve";
import type { RadarWeek } from "@/lib/api/ledger";

const copy = tr.cashRadar;
const fmt = (v: number) => String(v);
const weeks = Array.from({ length: 13 }, (_, i) => ({
  week: i + 1, start_date: "2027-01-01", end_date: "2027-01-07", end_balance_cents: (1_200_000 - i * 130_000) * 100,
})) as unknown as RadarWeek[];

function phone(narrow: boolean) {
  vi.stubGlobal("matchMedia", (q: string) => ({
    matches: narrow && q.includes("max-width"), media: q, addEventListener: () => {}, removeEventListener: () => {},
  }));
}
afterEach(() => vi.unstubAllGlobals());

const draw = () => render(<RadarCurve weeks={weeks} known selected={null} onSelect={() => {}} copy={copy} fmt={fmt} locale="tr-TR" />);

describe("mobil nakit grafiği", () => {
  it("a phone draws the narrow box: every one of the 13 points lies inside the picture and the svg has no minimum width", () => {
    phone(true);
    const { container } = draw();
    const svg = container.querySelector("[data-testid=radar-curve]") as SVGElement;
    const [minX, , w] = svg.getAttribute("viewBox")!.split(" ").map(Number);
    expect(w).toBeLessThan(420);
    expect(svg.getAttribute("class")).not.toMatch(/min-w-/);
    const xs = Array.from(container.querySelectorAll("circle")).filter((c) => c.getAttribute("r") !== null).map((c) => Number(c.getAttribute("cx")));
    expect(new Set(xs).size).toBe(13);
    for (const x of xs) {
      expect(x).toBeGreaterThanOrEqual(minX);
      expect(x).toBeLessThanOrEqual(minX + w);
    }
    expect(Math.max(...xs)).toBe(CURVE_WIDTH_NARROW);
  });

  it("a wide screen keeps the wide box", () => {
    phone(false);
    const { container } = draw();
    const [, , w] = container.querySelector("[data-testid=radar-curve]")!.getAttribute("viewBox")!.split(" ").map(Number);
    expect(w).toBeGreaterThan(CURVE_WIDTH);
    expect(buildCurve([1, 2], CURVE_WIDTH_NARROW).points[1].x).toBe(CURVE_WIDTH_NARROW);
    expect(CURVE_LEFT).toBeGreaterThan(80);
  });

  it("axis numbers are plain Turkish numbers: no 'B' (bin) or 'Mn' (milyon)", () => {
    phone(true);
    const { container } = draw();
    const labels = Array.from(container.querySelectorAll("[data-testid=curve-axis] text")).map((t) => t.textContent ?? "");
    expect(labels.length).toBeGreaterThan(2);
    for (const l of labels) expect(l).toMatch(/^[−0-9.]+$/);
    expect(labels.some((l) => /^\d{1,3}(\.\d{3})+$/.test(l))).toBe(true);
  });
});
