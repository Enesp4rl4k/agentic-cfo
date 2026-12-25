/**
 * The SWOT on the CEO page: no invented items, and a button that does what it says. `server-swot.json` holds what the
 * server's own routes answered (`/swot/analyze` to the old request, `/swot/from-job` to three stored reports).
 */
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
import { normalizeCEOResult } from "@/lib/ceo-result";
import { SAMPLE_CEO_WIRE } from "@/lib/demo-samples";
import ceoWire from "./fixtures/server-ceo.json";
import swotWire from "./fixtures/server-swot.json";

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

describe("the SWOT button", () => {
  /** Each route answers what the server answers, so a request to the wrong one shows here. */
  function server(fromJob: unknown) {
    api.post.mockImplementation((url: string) =>
      url === "/swot/from-job" ? Promise.resolve({ data: fromJob }) : Promise.resolve({ data: swotWire.analyze_with_job_id }));
  }
  const press = () => fireEvent.click(screen.getByRole("button", { name: "SWOT oluştur" }));

  it("builds the SWOT from the active analysis and says what it rests on", async () => {
    server(swotWire.from_job);
    render(<SWOTWidget jobId="j-1" />);
    expect(screen.getByText(/düğmesine basın/)).toBeInTheDocument();
    press();
    expect(await screen.findByText(swotWire.from_job.matrix.strengths[0].text)).toBeInTheDocument();
    expect(api.post).toHaveBeenCalledWith("/swot/from-job", { job_id: "j-1", use_llm: false });
    expect(screen.getByText(/Yalnızca CFO analizinin rakamlarından/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Yenile" })).toBeInTheDocument();
  });

  it("says when the analysis has no figures, and when they gave no item", async () => {
    server(swotWire.from_job_no_figures);
    const view = render(<SWOTWidget jobId="j-1" />);
    press();
    expect(await screen.findByText(/gelir-gider rakamı yok/)).toBeInTheDocument();
    view.unmount();
    server(swotWire.from_job_no_items);
    render(<SWOTWidget jobId="j-1" />);
    press();
    expect(await screen.findByText(/SWOT maddesi çıkmadı/)).toBeInTheDocument();
  });

  it("shows the server's reason when it refuses", async () => {
    api.post.mockRejectedValue(new Error("Bu analiz için rapor bulunamadı."));
    render(<SWOTWidget jobId="j-1" />);
    press();
    expect(await screen.findByRole("alert")).toHaveTextContent("SWOT oluşturulamadı. Bu analiz için rapor bulunamadı.");
  });

  it("does not show one analysis's SWOT under another, and offers no button without an analysis", async () => {
    server(swotWire.from_job);
    const text = swotWire.from_job.matrix.strengths[0].text;
    const view = render(<SWOTWidget jobId="j-1" />);
    press();
    await screen.findByText(text);
    view.rerender(<SWOTWidget jobId="j-2" />);
    expect(screen.queryByText(text)).toBeNull();
    view.rerender(<SWOTWidget jobId={null} />);
    expect(screen.queryByRole("button", { name: /SWOT|Yenile/ })).toBeNull();
  });
});

describe("the SWOT the CEO result carries", () => {
  const item = { text: "Güçlü net kâr marjı: %20.0", domain: "cfo" };
  const matrix = { strengths: [item], weaknesses: [], opportunities: [], threats: [] };

  it("is shown on the card, with the domains it judged and the ones it did not", () => {
    const view = normalizeCEOResult({ swot: matrix, swot_domains: ["cfo", "cto"] });
    render(<SWOTWidget data={view?.swot} />);
    expect(screen.getByText(item.text)).toBeInTheDocument();
    expect(screen.getByText(
      "Bu CEO analizinde değerlendirilen: Finans, Teknoloji. Değerlendirilmeyen: Pazarlama, İnsan kaynakları, Operasyon, Risk, Uyumluluk.",
    )).toBeInTheDocument();
  });

  it("claims no scope when the server named none", () => {
    render(<SWOTWidget data={normalizeCEOResult({ swot: matrix })?.swot} />);
    expect(screen.getByText(item.text)).toBeInTheDocument();
    expect(screen.queryByText(/değerlendirilen/)).toBeNull();
  });
});
