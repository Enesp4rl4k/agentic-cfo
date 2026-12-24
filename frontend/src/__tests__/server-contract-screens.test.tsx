/**
 * The comparison, analytics and CEO screens read what the server really writes. The fixtures were produced by running
 * the server functions themselves (`ComparisonReport.to_dict`, `BenchmarkEngine.build_full_comparison`,
 * `_infer_okrs`, `_build_slides`), not typed by hand.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { api } = vi.hoisted(() => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/api/client", async () => ({ ...(await vi.importActual<object>("@/lib/api/client")), apiClient: api }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("job=j-1"),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/",
}));
vi.mock("next/link", () => ({ default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a> }));
vi.mock("@/lib/api/semantic", () => ({
  getDecisionBrief: vi.fn().mockResolvedValue({ brief: null }),
  getSemanticHistory: vi.fn().mockResolvedValue([]),
  rebuildSemantic: vi.fn(), approveDecisionBrief: vi.fn(), metricSimulationHref: () => "/",
}));
vi.mock("@/components/ActionCenter", () => ({ ActionCenter: () => null }));
vi.mock("@/components/ceo/DomainDataSources", () => ({ DomainDataSources: () => null }));
vi.mock("@/components/ui/decision-brief-panel", () => ({ DecisionBriefPanel: () => null }));
vi.mock("@/components/ceo/SWOTWidget", () => ({ SWOTWidget: () => null }));
vi.mock("recharts", () => {
  const Null = () => null;
  const Box = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return {
    Area: Null, AreaChart: Box, Bar: Null, BarChart: Box, CartesianGrid: Null, Cell: Null, Legend: Null, Line: Null, LineChart: Box,
    ReferenceLine: Null, ResponsiveContainer: Box, Tooltip: Null, XAxis: Null, YAxis: Null,
  };
});

import AnalyticsPage from "@/app/(dashboard)/analytics/page";
import CeoPage from "@/app/(dashboard)/ceo/page";
import ComparisonPage from "@/app/(dashboard)/comparison/page";
import { getMessages } from "@/lib/i18n";
import benchmarkWire from "./fixtures/server-benchmark.json";
import ceoWire from "./fixtures/server-ceo.json";
import comparisonWire from "./fixtures/server-comparison.json";

const tr = getMessages("tr");
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

beforeEach(() => {
  api.get.mockReset();
  api.post.mockReset();
});

async function compare(data: unknown) {
  api.get.mockResolvedValue({ data: { data: { jobs: [
    { job_id: "job-jan", filename: "ocak.csv", status: "completed", created_at: "2026-01-31T00:00:00Z" },
    { job_id: "job-feb", filename: "subat.csv", status: "completed", created_at: "2026-02-28T00:00:00Z" },
  ], total: 2 } } });
  api.post.mockResolvedValue({ data: { data } });
  const view = wrap(<ComparisonPage />);
  fireEvent.click(await screen.findByLabelText(/ocak\.csv/));
  fireEvent.click(screen.getByLabelText(/subat\.csv/));
  fireEvent.click(screen.getByRole("button", { name: tr.comparison.selector.compare }));
  await screen.findByText(tr.comparison.changesHeading);
  return view;
}

const row = (label: string) => screen.getAllByText(label).map((e) => e.closest("tr")).find(Boolean)!.textContent!;
const card = (label: string) =>
  screen.getAllByText(label).map((e) => e.closest("div.rounded-lg.p-3")).find(Boolean)!.textContent!;

describe("comparison page on the server's response", () => {
  it("writes a margin once, names the periods and reads the change fields", async () => {
    const { container } = await compare(comparisonWire);
    const labels = tr.comparison.metrics.labels;
    expect(row(labels.gross_margin)).toContain("45.0%");
    expect(container.textContent).not.toContain("4500.0%");
    for (const period of comparisonWire.periods) expect(screen.getAllByText(period.label).length).toBeGreaterThan(0);
    // opex and cash_flow are opex_total and operating_cf on the wire.
    expect(row(labels.opex)).toMatch(/200\.000/);
    expect(row(labels.cash_flow)).toMatch(/90\.000/);
    // The server sends no per-period gross profit.
    expect(row(labels.gross_profit)).toContain("——");
    const revenue = card("Gelir");
    expect(revenue).toContain("20.0%");
    expect(revenue).toMatch(/1\.000\.000.*1\.200\.000/);
    // A margin change is not money.
    expect(card("Brüt Marj")).toContain("45.0%");
    expect(card("Brüt Marj")).not.toContain("₺");
  });

  it("colours a rise in cost as the server says, and writes a missing change as a dash", async () => {
    const data = structuredClone(comparisonWire) as { changes: Array<Record<string, unknown>> };
    Object.assign(data.changes[0], { pct_change: null, absolute_change: null, period_a: null, direction: "na" });
    await compare(data);
    expect(screen.getByText(/30\.0%/).className).toContain("text-red-400"); // OpEx +30%
    expect(card("Gelir")).toContain("——");
    expect(card("Gelir")).not.toContain("0.0%");
  });
});

describe("analytics page on the server's benchmark response", () => {
  it("draws the four metrics with their quartile and invents no percentile", async () => {
    api.get.mockImplementation((url: string) =>
      Promise.resolve({ data: { data: url.startsWith("/benchmark/") ? benchmarkWire : null } }));
    const { container } = wrap(<AnalyticsPage />);
    const names = tr.analytics.benchmark.metricNames;
    expect((await screen.findAllByText(names.opex_to_revenue)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(names.gross_margin).length).toBeGreaterThan(0);
    expect(screen.getAllByText(tr.analytics.benchmark.positions.top_25).length).toBeGreaterThan(0);
    expect(screen.getByText(benchmarkWire.overall_label)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/undefined|NaN|genel skor|Veri yok/);
  });

  it("says the data could not be loaded when the response has no metrics", async () => {
    api.get.mockResolvedValue({ data: { data: null } });
    wrap(<AnalyticsPage />);
    expect(await screen.findByText(tr.analytics.benchmark.loadError)).toBeInTheDocument();
  });
});

describe("CEO page and objectives without data", () => {
  it("names the unmeasured objectives and scores only the others", async () => {
    api.get.mockResolvedValue({ data: { data: { last_ceo_result: ceoWire } } });
    const { container } = wrap(<CeoPage />);
    // Two of the five objectives had data: the others are named and get no score.
    expect(await screen.findByText(/Ölçülen hedef: 2\/5\. .*Mühendislik Hızını Artır/)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/Puan: %?0(?!\d)/);
    // The scorecard is given the measured ones only, so it must not present them as all there are.
    expect(container.textContent).not.toMatch(/2 hedeften 2/);
    expect(container.textContent).toContain("5 hedeften 2'si ölçüldü");
  });

  it("says there is no data, not 0%, when no objective was measured", async () => {
    const okr = ceoWire.okr_status;
    const nothing = {
      ...okr,
      company_weighted_okr_score: null,
      objectives: okr.objectives.map((o) => ({
        ...o, score: null, key_results: o.key_results.map((kr) => ({ ...kr, actual: null, progress_pct: null })),
      })),
    };
    api.get.mockResolvedValue({ data: { data: { last_ceo_result: { ...ceoWire, okr_status: nothing } } } });
    wrap(<CeoPage />);
    expect(await screen.findByText(tr.roleDashboards.ceo.body.okrNoScore)).toBeInTheDocument();
    expect(screen.getByText(/Ölçülen hedef: 0\/5/)).toBeInTheDocument();
    expect(screen.queryByText(/Şirket Puanı/)).not.toBeInTheDocument();
  });
});

describe("CEO page on the server's board deck and OKR", () => {
  it("shows the deck, the 0–1 scores and names what was not measured", async () => {
    api.get.mockResolvedValue({ data: { data: { last_ceo_result: ceoWire } } });
    const { container } = wrap(<CeoPage />);
    expect(await screen.findByText(ceoWire.board_deck.slides[0].title)).toBeInTheDocument();
    expect(screen.getByText(ceoWire.board_deck.slides[0].narrative)).toBeInTheDocument();
    expect(screen.getByText(ceoWire.okr_status.objectives[0].title)).toBeInTheDocument();
    const company = `%${(ceoWire.okr_status.company_weighted_okr_score * 100).toFixed(0)}`;
    expect(screen.getAllByText(company).length).toBeGreaterThan(0);
    // A measured key result: progress_pct 80 is written %80,0, not %8000,0.
    expect(container.textContent).toContain("Net marj ≥ 15%%80,0");
    // An unmeasured one is named as such and gets no 0% row.
    expect(screen.getByText(/Veri yok: .*MTTR ≤ 2 saat/)).toBeInTheDocument();
    expect(container.textContent).not.toContain("MTTR ≤ 2 saat%0,0");
  });
});
