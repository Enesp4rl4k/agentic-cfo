/** The Command Center for a role the server refuses (a viewer): the permission sentence, not "Analiz başarısız". */
import React from "react";
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const refused = Object.assign(new Error("Forbidden"), { status: 403 });
const { client } = vi.hoisted(() => ({ client: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/api/client", () => ({ apiClient: client }));
vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { user: { role: "viewer" } } }) }));
vi.mock("@/lib/api/baslangic", () => ({ baslangicDurumu: async () => { throw refused; } }));
vi.mock("@/hooks/useCompanyContext", () => ({
  useContextSummary: () => ({ data: null }), useActiveCFOJob: () => null, useFullContext: () => ({ data: null }),
}));
vi.mock("@/lib/api/semantic", () => ({
  getDecisionBrief: async () => { throw refused; },
  getSemanticHistory: async () => [],
  getLiveDataStatus: async () => ({ live_sync_enabled: false, baseline_source: "" }),
  getSemanticMe: async () => ({ snapshot: null }),
  rebuildSemantic: vi.fn(), approveDecisionBrief: vi.fn(), metricSimulationHref: () => "/simulation",
}));
vi.mock("@/components/command-center/ConflictCard", () => ({ ConflictCard: () => null }));
vi.mock("@/components/command-center/LedgerCard", () => ({ LedgerCard: () => null }));
vi.mock("@/components/command-center/ReviewQueueCard", () => ({ ReviewQueueCard: () => null }));
vi.mock("@/components/ui/decision-log-panel", () => ({ DecisionLogPanel: () => null }));
vi.mock("@/components/macro/MacroStressTestCard", () => ({ MacroStressTestCard: () => null }));
vi.mock("@/components/ui/cross-agent-intelligence", () => ({ CrossAgentIntelligence: () => null }));

import CommandCenterPage from "@/app/(dashboard)/command-center/page";

describe("Command Center, refused", () => {
  it("says the role has no permission and offers no retry", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={qc}><CommandCenterPage /></QueryClientProvider>);
    expect((await screen.findByTestId("no-permission")).textContent).toBe("Bu bölümü görme yetkiniz yok — rolünüz: İzleyici");
    expect(screen.queryByText("Analiz başarısız")).toBeNull();
    expect(screen.queryByRole("button", { name: /Tekrar dene/ })).toBeNull();
  });
});
