/** The action analysis card shows one net effect and says which figures were not computed. */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { CounterfactualPanel } from "@/components/simulation/CounterfactualPanel";
import { tr } from "@/lib/i18n/messages/tr";
import { en } from "@/lib/i18n/messages/en";
import type { DomainEffect, MultidomainCFResult, MultidomainScenario } from "@/lib/api/simulation";

const effect = (domain: string, amount: number | null): DomainEffect => ({
  domain, label: domain, impact_score: 0.5, financial_impact_try: amount, key_metrics: {}, risks: [],
  opportunities: [], timeline_months: 2,
});
const empty = (name: string): MultidomainScenario => ({
  name, multiplier: null, net_financial_impact_try: null, overall_score: null, recommendation: null,
  domain_effects: [], not_computed_reason: "Bu taraf için varsayım girilmedi.",
});
const state = vi.hoisted(() => ({ net: 0 }));
const result = (net: number): MultidomainCFResult => ({
  action_type: "marketing_investment", action_description: "", action_params: {}, confidence: 0.7,
  executive_summary: "özet",
  scenarios: [
    empty("iyimser"),
    { name: "baz", multiplier: 1, net_financial_impact_try: net, overall_score: 5, recommendation: "öneri",
      domain_effects: [effect("cfo", net), effect("cmo", null), effect("coo", null)] },
    empty("kotumser"),
  ],
});

vi.mock("@/hooks/useSimulation", async (original) => {
  const hook = () => ({ result: result(state.net), loading: false, error: null, analyze: vi.fn() });
  return { ...(await original<object>()), useHeadcountCF: hook, useMarketingCF: hook, useTechCF: hook };
});

vi.mock("@/hooks/useI18n", async () => {
  const { tr } = await import("@/lib/i18n/messages/tr");
  return { useI18n: () => ({ locale: "tr", t: tr }) };
});

describe("CounterfactualPanel", () => {
  it("shows one net amount; the other domains point at the finance line", () => {
    state.net = 2_400_000;
    render(<CounterfactualPanel initialAction="marketing_invest" />);
    expect(screen.getAllByText("+₺2.400.000")).toHaveLength(2); // the total and the finance line: the same figure
    expect(screen.getAllByText(tr.simulation.actionResult.inFinance)).toHaveLength(2);
  });

  it("writes the minus of a loss", () => {
    state.net = -530_000;
    render(<CounterfactualPanel initialAction="marketing_invest" />);
    expect(screen.getAllByText("−₺530.000")).toHaveLength(2);
  });

  it("says no assumption was entered instead of an optimistic or pessimistic figure", () => {
    state.net = 2_400_000;
    render(<CounterfactualPanel initialAction="marketing_invest" />);
    expect(screen.getAllByText(tr.simulation.actionResult.noAssumption)).toHaveLength(2);
    fireEvent.click(screen.getByText("kotumser"));
    expect(screen.getByText(tr.simulation.actionResult.noAssumptionHelp)).toBeDefined();
    expect(screen.queryByText("+₺2.400.000")).toBeNull();
  });

  it("has the texts in both languages", () => {
    expect(Object.keys(en.simulation.actionResult)).toEqual(Object.keys(tr.simulation.actionResult));
  });
});
