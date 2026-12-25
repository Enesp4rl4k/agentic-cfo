/**
 * A cascade figure made by a fixed coefficient is labelled where it is shown, and the page's note does not claim
 * an industry source the rules do not have.
 */
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const post = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", () => ({ apiClient: { post, get: vi.fn() } }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({ org: null, loading: false, error: null, refresh: () => {}, hasTrPack: true, baseCurrency: "TRY", locale: "tr-TR" }),
}));
vi.mock("@/hooks/useCompanyContext", () => ({ useFullContext: () => ({ data: undefined }) }));
vi.mock("@/hooks/useCurrencyFormat", () => ({ useCurrencySymbol: () => "" }));

import { CascadePanel } from "@/components/simulation/CascadePanel";
import CascadeSimulatorPage from "@/app/(dashboard)/risk/cascade/page";
import { en } from "@/lib/i18n/messages/en";
import { tr } from "@/lib/i18n/messages/tr";

const LABEL = /tahmini — genel varsayım/;

function show(ui: React.ReactElement) {
  return render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);
}

const scenario = (name: string, score: number) => ({
  name, multiplier: 1, overall_risk_score: score, recovery_months: 3, cascade_chain: [],
  domain_impacts: [{
    domain: "chro", impact_level: "high", impact_score: 0.6, triggered_by: "cfo", delay_months: 2,
    description: "d", quantified_impact: {}, mitigations: [], secondary_triggers: [],
  }],
});

describe("cascade figures", () => {
  it("labels each scenario score and the delay in the simulation panel", async () => {
    post.mockResolvedValueOnce({ data: {
      scenarios: [scenario("iyimser", 41), scenario("baz", 52), scenario("kötümser", 63)],
      executive_summary: "s", immediate_actions: [],
    } });
    show(<CascadePanel />);
    fireEvent.click(screen.getByText("Simülasyonu Çalıştır"));
    for (const score of ["41/100", "52/100", "63/100"]) {
      const tab = (await screen.findByText(score)).closest("button")!;
      expect(within(tab).getByText(LABEL)).toBeTruthy();
    }
    expect(screen.getByText(/2ay gecikme/).textContent).toMatch(LABEL);
  });

  it("labels the scores and durations on the risk cascade page and claims no source", async () => {
    post.mockResolvedValueOnce({ data: { error: null, data: {
      simulation_id: "x", trigger_type: "revenue_drop", trigger_description: "t", severity: "high",
      overall_risk_score: 68, overall_risk_level: "high", executive_summary: "s", cascade_sequence: [],
      recommended_priorities: [], estimated_recovery_weeks: 12,
      domain_impacts: [{ domain: "CFO / Finance", impact_level: "high", impact_score: 63, primary_effect: "p",
        secondary_effects: [], recommended_actions: [], time_to_impact_weeks: 2 }],
    } } });
    show(<CascadeSimulatorPage />);
    expect(screen.getByText(/şirket verinizden hesaplanmadı/)).toBeTruthy();
    expect(screen.queryByText(/sektörde kabul gören/)).toBeNull();
    fireEvent.click(screen.getByText(tr.risk.cascade.run));
    await waitFor(() => expect(screen.getByText("68")).toBeTruthy());
    for (const figure of ["68", "63", /~12 hafta/, /^2 hafta içinde/]) {
      const el = screen.getByText(figure);
      expect(`${el.textContent} ${el.parentElement!.textContent}`).toMatch(LABEL);
    }
  });

  it("has the note and the label in both languages", () => {
    expect(en.risk.cascade.assumptionNote).toMatch(/not calculated from your company data/);
    expect(en.risk.cascade.assumed).toMatch(/general assumption/);
  });
});
