/**
 * Two chart defects: a long category label ("Satılan malın maliyeti (COGS)") ran past the left edge of the P&L waterfall,
 * and the CFO view's expense bars were the near-black `--chart-primary` instead of the P&L's category colours.
 */
import React from "react";
import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import { CATEGORY_TICK_MAX, CategoryTick, shortCategory } from "@/components/pnl/CategoryTick";
import { EXPENSE_COLORS, expenseColor } from "@/components/pnl/chart-style";

const LONG = "Satılan malın maliyeti (COGS)";

describe("a long category label on an axis", () => {
  it("is cut with an ellipsis, a short one is left alone", () => {
    const cut = shortCategory(LONG);
    expect(Array.from(cut).length).toBeLessThanOrEqual(CATEGORY_TICK_MAX);
    expect(cut.endsWith("…")).toBe(true);
    expect(shortCategory("Gelir")).toBe("Gelir");
  });

  it("keeps its full text as the hover title and the accessible name", () => {
    const { container } = render(<svg><CategoryTick x={100} y={10} payload={{ value: LONG }} /></svg>);
    expect(container.querySelector("title")?.textContent).toBe(LONG);
    const text = container.querySelector("text");
    expect(text?.getAttribute("aria-label")).toBe(LONG);
    expect(text?.textContent).not.toBe(LONG);
    expect(text?.getAttribute("text-anchor")).toBe("end");
  });
});

describe("expense colours", () => {
  it("are the P&L's category palette, not the near-black chart token", () => {
    for (const key of ["cogs", "salary", "rent", "utilities", "marketing", "technology", "other_expense"]) {
      expect(EXPENSE_COLORS[key]).toBeTruthy();
      expect(expenseColor(key)).not.toContain("--chart-primary");
    }
    expect(expenseColor("something_new")).toBe("var(--muted-foreground)");
    expect(new Set(Object.values(EXPENSE_COLORS)).size).toBe(Object.keys(EXPENSE_COLORS).length);
  });
});
