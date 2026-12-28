/** The HR and CTO pages show a stored score only when the record says which way it counts. */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { client } = vi.hoisted(() => ({ client: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/api/client", () => ({ apiClient: client }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/components/domains/DomainPanel", () => ({ DomainPanel: () => null }));
vi.mock("@/components/cto/GitHubConnectorCard", () => ({ GitHubConnectorCard: () => null }));

import CHROPage from "@/app/(dashboard)/chro/page";
import CTOPage from "@/app/(dashboard)/cto/page";
import { hrHealth } from "@/lib/hr-health";
import { normalizeCTOResult } from "@/lib/cto-result";
import { getMessages } from "@/lib/i18n";

const body = getMessages("tr").roleDashboards;

function show(Page: React.ComponentType, stored: object) {
  client.get.mockResolvedValue({ data: { data: stored } });
  render(<QueryClientProvider client={new QueryClient()}><Page /></QueryClientProvider>);
}

afterEach(() => { cleanup(); vi.clearAllMocks(); });

const chro = (headcount: object | null, summary: object = {}) => ({
  headcount, chro_summary: { chro_health_score: 8, narrative: "Özet metni", ...summary },
});
const OLD = chro({ total_headcount: 5 });
const NEW = chro({ total_headcount: 5, total_fte: 4.5 });

describe("the HR score", () => {
  it.each([
    ["labelled", chro(null, { score_scale: "health_0_10" }), 8],
    ["unlabelled, with total_fte", NEW, 8],
    ["unlabelled, without total_fte", OLD, null],
    ["unlabelled, no headcount section", chro(null), null],
    ["another scale stated", chro({ total_fte: 4 }, { score_scale: "risk_0_10" }), null],
    ["labelled, no score", chro(null, { score_scale: "health_0_10", chro_health_score: null }), null],
  ])("%s", (_name, stored, expected) => {
    expect(hrHealth(stored)).toBe(expected);
  });

  const cell = async () => (await screen.findByText(body.chro.body.hrScore)).nextElementSibling!.textContent;

  it("is a dash on the page when its direction is unknown, and the rest of the summary stays", async () => {
    show(CHROPage, { last_chro_result: OLD });
    expect(await cell()).toBe("—");
    expect(screen.getByText("Özet metni")).toBeInTheDocument();
  });

  it("is shown on the page when it is known", async () => {
    show(CHROPage, { last_chro_result: NEW });
    expect(await cell()).toBe("8.0/10");
  });
});

describe("the severity of an HR risk or alert", () => {
  it("is written in Turkish, not as the backend code", async () => {
    show(CHROPage, { last_chro_result: chro(
      { total_headcount: 5, alerts: [{ level: "warning", message: "Alarm metni" }, { level: "info", message: "Bilgi metni" }] },
      { top_risks: [
        { severity: "critical", description: "Birinci risk" },
        { severity: "warning", description: "İkinci risk" },
      ] },
    ) });
    const label = async (text: string) => (await screen.findByText(text)).querySelector("span")!.textContent;
    expect(await label("Birinci risk")).toBe("Kritik");
    expect(await label("İkinci risk")).toBe("Uyarı");
    expect(await label("Alarm metni")).toBe("Uyarı");
    expect(await label("Bilgi metni")).toBe("Bilgi");
  });
});

describe("the CTO score", () => {
  const infra = { total_cost_cents: 100, waste_estimate_cents: 0 };

  it("of an unknown scale is not shown; the measured sections stay", async () => {
    show(CTOPage, { last_cto_result: { infra, cto_summary: { overall_health_score: 80, velocity_trend: "up" } } });
    expect(await screen.findByText(body.cto.body.newAnalysis)).toBeInTheDocument();
    expect(screen.queryByText(body.cto.body.healthScoreHeading)).toBeNull();
    expect(document.body.textContent).not.toContain("80.0/10");
  });

  it("of the CTO pipeline is shown as before", async () => {
    show(CTOPage, { last_cto_result: { infra, cto_summary: { overall_health_score: 2.3, score_scale: "risk_0_10" } } });
    expect(await screen.findByText("2.3/10")).toBeInTheDocument();
  });

  it("keeps its written decimals", () => {
    for (let i = 0; i <= 100; i++) {
      const summary = { overall_health_score: i / 10, component_scores: {} };
      expect(normalizeCTOResult({ cto_summary: summary })!.cto_summary!.overall_health_score).toBe(i / 10);
    }
  });
});
