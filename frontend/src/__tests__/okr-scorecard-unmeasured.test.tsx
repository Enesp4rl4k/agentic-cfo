/** An objective with no measured key result is missing, not a zero in the average. */
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render } from "@testing-library/react";

const orgState = vi.hoisted(() => ({ locale: "tr-TR" }));

vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: orgState.locale, base_currency: "TRY" },
    loading: false,
    error: null,
    refresh: () => {},
    hasTrPack: orgState.locale.startsWith("tr"),
    baseCurrency: "TRY",
    locale: orgState.locale,
  }),
}));

import { OKRWeightedScorecard } from "@/components/ceo/OKRScorecard";

function objective(id: string, score: number, measured: boolean) {
  return {
    objective_id: id,
    name: id,
    weight: 0.2,
    score,
    momentum: "stable" as const,
    key_results: measured ? [{ name: `kr-${id}`, progress: score }] : [],
  };
}

function textOf(objectives: ReturnType<typeof objective>[]) {
  return render(<OKRWeightedScorecard companyScore={0.24} objectives={objectives} />).container.textContent!;
}

const mixed = [objective("a", 0.8, true), objective("b", 0.4, true), objective("c", 0, false)];
const none = [objective("a", 0, false), objective("b", 0, false)];

describe("OKR average score", () => {
  afterEach(() => {
    cleanup();
    orgState.locale = "tr-TR";
  });

  it("averages only the measured objectives and says how many", () => {
    const text = textOf(mixed);
    expect(text).toContain("Ortalama Puan%60");
    expect(text).toContain("3 hedeften 2'si ölçüldü");
  });

  it("says there is no data when nothing was measured", () => {
    const text = textOf(none);
    expect(text).toContain("Ortalama PuanVeri yok");
    expect(text).not.toContain("ölçüldü");
  });

  it("says there is no data when there are no objectives", () => {
    expect(textOf([])).toContain("Ortalama PuanVeri yok");
  });

  it.each([
    [1, "1'i"],
    [3, "3'ü"],
    [6, "6'sı"],
    [9, "9'u"],
    [10, "10'u"],
    [20, "20'si"],
  ])("writes the Turkish suffix for %i", (count, written) => {
    const objectives = Array.from({ length: count }, (_, i) => objective(`o${i}`, 0.5, true));
    expect(textOf(objectives)).toContain(`${count} hedeften ${written} ölçüldü`);
  });

  it("is in English on the English interface, headings included", () => {
    orgState.locale = "en-US";
    const text = textOf(mixed);
    for (const shown of [
      "OKR weighted scorecard",
      "Company score24%",
      "Weight: 20.0%",
      "Score: 80%",
      "Weighted score: 16%",
      "Average score60%",
      "2 of 3 objectives measured",
      "Weighted average24%",
    ]) expect(text).toContain(shown);
    expect(text).not.toMatch(/Puan|Ağırlık|hedeften/);
  });
});
