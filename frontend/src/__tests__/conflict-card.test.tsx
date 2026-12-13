/** The conflicts section speaks plain Turkish and never prints an empty "CFO: â€”" pair or a consensus score. */
import React from "react";
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

const { conflicts } = vi.hoisted(() => ({ conflicts: { current: [] as unknown[] } }));
vi.mock("@/hooks/useConflicts", () => ({
  useConflicts: () => ({ data: { count: conflicts.current.length, conflicts: conflicts.current }, isLoading: false, isError: false }),
  useResolveConflict: () => ({ mutate: vi.fn(), isPending: false }),
  useRunConsensus: () => ({ mutate: vi.fn(), isPending: false }),
}));

vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Örnek A.Ş.", locale: "tr-TR", base_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, hasTrPack: true, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));

import { getMessages } from "@/lib/i18n";
import { ConflictCard } from "@/components/command-center/ConflictCard";

const tr = getMessages("tr");

const base = {
  id: "c1", topic: "growth_vs_cash", status: "open", severity: "high", resolution: null,
  created_at: null, consensus_score: 0.2, agent_a: "cfo", agent_b: "canonical",
};

describe("ConflictCard wording", () => {
  it("shows no empty claim lines and no consensus score", () => {
    conflicts.current = [{ ...base, claim_a: { metric_id: "x", value: 1 }, claim_b: null }];
    const { container } = render(<ConflictCard />);

    expect(screen.getByText(tr.conflicts.title)).toBeTruthy();
    expect(container.textContent).not.toMatch(/â€”/);
    expect(container.textContent).not.toMatch(/uzlaÅŸma/i);
    expect(container.textContent).not.toMatch(/0[.,]20/);
    expect(container.textContent).not.toMatch(/Ã§atÄ±ÅŸma/i);
  });

  it("shows a claim line only when the side says something in words", () => {
    conflicts.current = [{ ...base, claim_a: { summary: "Gelir arttÄ±" }, claim_b: { summary: "Tahsilat dÃ¼ÅŸtÃ¼" } }];
    render(<ConflictCard />);

    expect(screen.getByText("Gelir arttÄ±")).toBeTruthy();
    expect(screen.getByText("Tahsilat dÃ¼ÅŸtÃ¼")).toBeTruthy();
  });
});
