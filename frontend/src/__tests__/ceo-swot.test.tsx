/** The SWOT on the CEO page: no invented items. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

const { api, demo, workspace } = vi.hoisted(() => ({
  api: { get: vi.fn(), post: vi.fn() },
  demo: { on: false },
  workspace: { activeCFOJobId: null as string | null, orgId: null as string | null },
}));
vi.mock("@/lib/api/client", async () => ({ ...(await vi.importActual<object>("@/lib/api/client")), apiClient: api }));
vi.mock("@/store/companyContext", () => ({ useCompanyContextStore: () => workspace }));
vi.mock("@/lib/demo-samples", async () => ({
  ...(await vi.importActual<object>("@/lib/demo-samples")), isDemoMode: () => demo.on,
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/lib/api/semantic", () => ({
  getDecisionBrief: vi.fn().mockResolvedValue({ brief: null }),
  getSemanticHistory: vi.fn().mockResolvedValue([]),
  rebuildSemantic: vi.fn(), approveDecisionBrief: vi.fn(),
}));
vi.mock("@/components/ActionCenter", () => ({ ActionCenter: () => null }));
vi.mock("@/components/ceo/DomainDataSources", () => ({ DomainDataSources: () => null }));
vi.mock("@/components/ui/decision-brief-panel", () => ({ DecisionBriefPanel: () => null }));
vi.mock("@/components/ceo/OutlookChart", () => ({ OutlookChart: () => null }));

import CeoPage from "@/app/(dashboard)/ceo/page";
import { SWOTWidget } from "@/components/ceo/SWOTWidget";
import { SAMPLE_CEO_WIRE } from "@/lib/demo-samples";
import ceoWire from "./fixtures/server-ceo.json";

const INVENTED = /NPS|müşteri memnuniyeti|APAC|Tek ürün bağımlılığı/;
const sampleItem = (SAMPLE_CEO_WIRE.swot as { strengths: string[] }).strengths[0];

beforeEach(() => {
  api.get.mockReset();
  api.post.mockReset();
  demo.on = false;
  workspace.activeCFOJobId = null;
  workspace.orgId = null;
});

describe("a company without a SWOT", () => {
  it("gets an empty state on the page, not invented strengths", async () => {
    api.get.mockResolvedValue({ data: { data: { last_ceo_result: ceoWire } } });
    const { container } = render(<CeoPage />);
    await screen.findByText(ceoWire.board_deck.slides[0].title);
    expect(container.textContent).not.toMatch(INVENTED);
    expect(screen.getByText("Henüz SWOT analizi yok")).toBeInTheDocument();
    expect(screen.getByText(/önce CFO analizini/)).toBeInTheDocument();
  });

  it("does not keep the demo sample's items once a real result has replaced the sample", async () => {
    demo.on = true;
    workspace.orgId = "org-1";
    api.get.mockResolvedValue({ data: { data: { company_name: "Örnek" } } });
    api.post.mockResolvedValue({ data: { data: ceoWire, error: null } });
    render(<CeoPage />);
    expect(await screen.findByText(sampleItem)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Yönetim özetini yenile" }));
    await screen.findByText(ceoWire.board_deck.slides[0].title);
    await waitFor(() => expect(screen.queryByText(sampleItem)).toBeNull());
  });

  it("shows the items it was given", () => {
    render(<SWOTWidget data={{ strengths: ["Net marj yüksek"], weaknesses: [], opportunities: [], threats: [] }} />);
    expect(screen.getByText("Net marj yüksek")).toBeInTheDocument();
    expect(screen.queryByText("Henüz SWOT analizi yok")).toBeNull();
  });
});
