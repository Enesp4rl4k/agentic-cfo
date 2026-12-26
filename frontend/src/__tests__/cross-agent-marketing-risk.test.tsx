/**
 * The marketing score counts problems (0-10, higher = worse; `cmo/orchestrator`). The growth insight read it as "higher
 * is better": it fired for the best marketing and stayed silent for the worst.
 */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { CrossAgentIntelligence } from "@/components/ui/cross-agent-intelligence";

vi.mock("@/hooks/useI18n", async () => {
  const { tr } = await import("@/lib/i18n/messages/tr");
  return { useI18n: () => ({ locale: "tr", t: tr }) };
});

const show = (cmo_summary: Record<string, unknown> | null, pnl: Record<string, unknown> | null = { gross_margin: 0.1 }) =>
  render(<CrossAgentIntelligence context={{
    last_cfo_result: pnl && { pnl }, last_chro_result: null, last_cto_result: null,
    last_cmo_result: cmo_summary && { cmo_summary }, last_risk_result: null,
  } as never} />);

const crisis = () => screen.queryByText("Büyüme Verimliliği Krizi");

describe("growth insight and the marketing score", () => {
  it("fires for a high marketing risk beside a thin gross margin", () => {
    show({ overall_marketing_score: 8 });
    expect(crisis()).toBeTruthy();
  });

  it.each([
    ["marketing is healthy", { overall_marketing_score: 2 }, { gross_margin: 0.1 }],
    ["the score is the perfect 0", { overall_marketing_score: 0 }, { gross_margin: 0.1 }],
    ["nobody measured the score", { overall_marketing_score: null }, { gross_margin: 0.1 }],
    ["the summary has no score", { narrative: "x" }, { gross_margin: 0.1 }],
    ["there is no marketing analysis", null, { gross_margin: 0.1 }],
    ["the gross margin is not computed", { overall_marketing_score: 8 }, { gross_margin: null }],
    ["there is no finance analysis", { overall_marketing_score: 8 }, null],
    ["the gross margin is wide", { overall_marketing_score: 8 }, { gross_margin: 0.5 }],
  ])("says nothing when %s", (_name, summary, pnl) => {
    show(summary, pnl);
    expect(crisis()).toBeNull();
  });
});
