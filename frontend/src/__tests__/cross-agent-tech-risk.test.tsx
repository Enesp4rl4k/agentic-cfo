/**
 * The CTO score counts problems (0-10, higher = worse). The talent-cash insight read it as "higher is better": it fired
 * for the healthiest technology and stayed silent for the worst.
 */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { CrossAgentIntelligence } from "@/components/ui/cross-agent-intelligence";

vi.mock("@/hooks/useI18n", async () => {
  const { tr } = await import("@/lib/i18n/messages/tr");
  return { useI18n: () => ({ locale: "tr", t: tr }) };
});

const show = (cto_summary: Record<string, unknown> | null, pnl: Record<string, unknown> = {}) =>
  render(<CrossAgentIntelligence context={{
    last_cfo_result: { pnl, forecast: { runway: { status: "computed", level: "warning", runway_months: 2.5 } } },
    last_chro_result: { attrition: { annualized_attrition_rate: 0.3 } },
    last_cto_result: cto_summary && { cto_summary }, last_cmo_result: null, last_risk_result: null,
  } as never} />);

const cascade = () => screen.queryByText("Yetenek-Nakit Kaskadı");
const squeeze = () => screen.queryByText("Faaliyet Gideri Baskısı");

describe("talent-cash insight and the technology score", () => {
  it("fires for a high technology risk", () => {
    show({ overall_health_score: 8, score_scale: "risk_0_10" });
    expect(cascade()).toBeTruthy();
  });

  it("stays silent for a healthy technology", () => {
    show({ overall_health_score: 2, score_scale: "risk_0_10" });
    expect(cascade()).toBeNull();
  });

  it("knows an older CTO analysis by its component scores", () => {
    show({ overall_health_score: 8, component_scores: { infra: 8 } });
    expect(cascade()).toBeTruthy();
  });

  it.each([
    ["no CTO analysis", null],
    ["a score nobody measured", { overall_health_score: null, score_scale: "risk_0_10" }],
    ["a score of unknown scale", { overall_health_score: 80 }],
    ["a low score of unknown scale", { overall_health_score: 3 }],
  ])("says nothing for %s", (_name, summary) => {
    show(summary);
    expect(cascade()).toBeNull();
  });
});

describe("expense insight", () => {
  const pnl = { revenue: 1000, net_margin: 0.01 };

  it("adds up the expense lines the stored report keeps", () => {
    show(null, { ...pnl, opex: { salary: 300, rent: 150 } });
    expect(squeeze()).toBeTruthy();
    expect(screen.getByText(/%45/)).toBeTruthy();
  });

  it.each([
    ["one line is missing", { ...pnl, opex: { salary: 600, rent: null } }],
    ["there is no income", { ...pnl, revenue: null, opex: { salary: 600 } }],
    ["the expenses are low", { ...pnl, opex: { salary: 100 } }],
  ])("says nothing when %s", (_name, figures) => {
    show(null, figures);
    expect(squeeze()).toBeNull();
  });
});
