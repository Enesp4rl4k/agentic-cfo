/** The Command Center asks for no analysis it has no inputs for, and does not wait on one. */
import React from "react";
import { afterEach, describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { client, brief } = vi.hoisted(() => ({ client: { get: vi.fn(), post: vi.fn() }, brief: { error: null as Error | null } }));
vi.mock("@/lib/api/client", () => ({ apiClient: client }));
vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { user: { role: "owner" } } }) }));
vi.mock("@/lib/api/baslangic", () => ({ baslangicDurumu: async () => ({ tamamlanan_analiz: 1 }) }));
vi.mock("@/hooks/useCompanyContext", () => ({
  useContextSummary: () => ({ data: { company_name: "Kaya Mensucat" } }),
  useActiveCFOJob: () => "job-1",
  useFullContext: () => ({ data: null }),
}));
vi.mock("@/lib/api/semantic", () => ({
  getDecisionBrief: async () => {
    if (brief.error) throw brief.error;
    return {
    period_key: "2026-11",
    brief: {
      period: "2026-11", currency: "TRY", locale: "tr-TR", headline: "Şirket sağlığı 80/100", health_score: 80,
      findings: [], options: [], recommendation: null, conflicts: [], awaiting_review: false,
      generated_at: "2026-12-01T00:00:00Z", schema_version: "1",
    },
  };
  },
  getSemanticHistory: async () => [],
  getLiveDataStatus: async () => ({ live_sync_enabled: false, baseline_source: "" }),
  getSemanticMe: async () => ({ snapshot: null }),
  rebuildSemantic: vi.fn(),
  approveDecisionBrief: vi.fn(),
  metricSimulationHref: () => "/simulation",
}));
vi.mock("@/components/command-center/ConflictCard", () => ({ ConflictCard: () => null }));
vi.mock("@/components/command-center/LedgerCard", () => ({ LedgerCard: () => null }));
vi.mock("@/components/command-center/ReviewQueueCard", () => ({ ReviewQueueCard: () => null }));
vi.mock("@/components/ui/decision-log-panel", () => ({ DecisionLogPanel: () => null }));
vi.mock("@/components/macro/MacroStressTestCard", () => ({ MacroStressTestCard: () => null }));
vi.mock("@/components/ui/cross-agent-intelligence", () => ({ CrossAgentIntelligence: () => null }));

import CommandCenterPage from "@/app/(dashboard)/command-center/page";

describe("Command Center page", () => {
  afterEach(() => { brief.error = null; });

  it("renders the brief without ever calling /ceo/analyze", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={qc}><CommandCenterPage /></QueryClientProvider>);

    expect(await screen.findByText("Şirket sağlığı 80/100")).toBeTruthy();
    const urls = [...client.post.mock.calls, ...client.get.mock.calls].map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/ceo/analyze"))).toBe(false);
    expect(urls.some((u) => u.includes("/csuite"))).toBe(false);
    expect(client.post).not.toHaveBeenCalled();
  });

  it.each([
    [403, "no-permission"],
    [500, "alert"],
  ])("a brief that could not be read (%s) is said, never shown as 'no brief yet'", async (status, marker) => {
    brief.error = Object.assign(new Error("x"), { status });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={qc}><CommandCenterPage /></QueryClientProvider>);
    const notice = marker === "alert" ? await screen.findByRole("alert") : await screen.findByTestId(marker);
    expect(notice).toBeTruthy();
    expect(screen.queryByText(/Henüz karar brifi yok/)).toBeNull();
  });
});
