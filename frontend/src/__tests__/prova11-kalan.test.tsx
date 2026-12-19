/**
 * Prova 11, kalan bulgular: a route built from statement history alone says what it rests on (in the sentence and
 * under the lowest-cash figure), and the paper is the light theme on every page, with no empty trailing page.
 */
import React from "react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { noBasis } from "./dashboard-mocks";

const getCashRadar = vi.fn();

vi.mock("@/lib/api/ledger", () => ({
  getAssumedSettlements: vi.fn().mockResolvedValue([]),
  undoSettlement: vi.fn(),
  getCashRadar: (...args: unknown[]) => getCashRadar(...args),
  getMondayBriefing: vi.fn().mockResolvedValue(null),
  respondToBriefing: vi.fn(),
}));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: "tr-TR", base_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, hasTrPack: true, focusMode: false, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import NakitRadariPage from "@/app/(dashboard)/nakit-radari/page";
import { PrintHeader } from "@/components/shell/PrintHeader";
import { tr } from "@/lib/i18n/messages/tr";

const week = (n: number, close: number) => ({
  week: n, start_date: `2026-12-${String(n).padStart(2, "0")}`, end_date: `2026-12-${String(n + 6).padStart(2, "0")}`,
  inflow_cents: 0, outflow_cents: 0, net_cents: 0, end_balance_cents: close * 100,
  receivables: [], payables: [], inflow_basis: noBasis, outflow_basis: noBasis,
});
const radar = (over: Record<string, unknown> = {}) => ({
  anchor_date: "2026-12-01", starting_cash_cents: 100_000 * 100, starting_cash_as_of: "2026-12-01",
  weeks: [week(1, 100_000), week(2, 90_000)], shortfall: null, overdue_receivables: [], overdue_payables_cents: 0,
  undated_receivables_cents: 0, undated_payables_cents: 0, beyond_horizon_cents: 0, other_currency_items: 0, not_included: [], ...over,
});
function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><NakitRadariPage /></QueryClientProvider>);
}

describe("bulgu 5: rahatlatıcı cümle yalnız bildiğini söyler", () => {
  it("the history-only sentence says it is not an assurance and that rent, payroll and tax were not entered", () => {
    for (const s of [tr.cashRadar.noGapHistory, tr.cashRadar.noGapHistoryScoped]) {
      expect(s).toContain("kira, maaş ve vergi gibi ödemeler girilmedi");
      expect(s).toContain("bu bir güvence değil");
      expect(s).toContain("tahmini çıkışlara göre");
      expect(s).not.toMatch(/eksiye düşmüyor/);
    }
  });

  it("the lowest-cash figure carries what it rests on when nothing was entered", async () => {
    getCashRadar.mockResolvedValue(radar({ verdict: { state: "clear", evidence: "history" } }));
    show();
    const note = await screen.findByTestId("lowest-basis-note");
    expect(note.textContent).toBe("Yalnız ekstre geçmişinden çıkarılan tahminlerle; kira, maaş ve vergi girilmedi.");
  });

  it("a payload that does not say what it rests on is treated as history only", async () => {
    getCashRadar.mockResolvedValue(radar());
    show();
    expect((await screen.findByTestId("lowest-basis-note")).textContent).toContain("ekstre geçmişinden");
  });

  it("a partly entered route names what is missing, and a fully entered one adds nothing", async () => {
    getCashRadar.mockResolvedValue(radar({ verdict: { state: "clear", evidence: "partial", missing: ["rent", "tax"] } }));
    const { unmount } = show();
    expect((await screen.findByTestId("lowest-basis-note")).textContent).toBe("Girilen kalemlere göre; kira ve vergi girilmedi.");
    unmount();
    getCashRadar.mockResolvedValue(radar({ verdict: { state: "clear", evidence: "entered", missing: [] } }));
    show();
    await screen.findByText(tr.cashRadar.lowestCash);
    expect(screen.queryByTestId("lowest-basis-note")).toBeNull();
  });
});

describe("bulgu 6: kâğıt her sayfada açık tema, sondaki boş sayfa yok", () => {
  const css = readFileSync(join(process.cwd(), "src/styles/globals.css"), "utf8");
  const print = css.slice(css.indexOf("@media print"));

  it("the print block forces the light theme variables even when the dark class is on the page", () => {
    expect(css).toContain("@media print");
    expect(print).toMatch(/:root,\s*\.dark\s*\{/);
    expect(print).toMatch(/--background:\s*#fff/);
    expect(print).toMatch(/--foreground:\s*#1a1a1f/);
    expect(print).toMatch(/html,\s*body\s*\{[^}]*background:\s*#fff\s*!important/);
    expect(print).toContain('[class*="text-amber-"]');
  });

  it("the shell does not stretch to a full screen on paper (an empty trailing page)", () => {
    const layout = readFileSync(join(process.cwd(), "src/app/(dashboard)/layout.tsx"), "utf8");
    expect(layout).toMatch(/flex min-h-screen bg-background print:block print:min-h-0/);
  });

  const read = (p: string) => readFileSync(join(process.cwd(), p), "utf8");

  it("a week strip wraps instead of running off the page, and the screen-only navigation and cheque buttons are not printed", () => {
    expect(read("src/app/(dashboard)/takvim/page.tsx")).toContain("print:flex-wrap print:overflow-visible");
    expect(read("src/components/brand-app/OodaFooter.tsx")).toContain("pt-5 print:hidden");
    for (const f of ["AddForm", "BulkAdd", "CekRow"]) expect(read(`src/components/cek-senet/${f}.tsx`)).toContain("print:hidden");
  });

  it("every dashboard page carries the company name and the print day, visible only on paper", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-20T09:00:00Z"));
    try {
      render(<PrintHeader />);
    } finally {
      vi.useRealTimers();
    }
    const line = screen.getByTestId("print-header");
    expect(line.textContent).toBe("Test Org · 20 Aralık 2026 tarihinde yazdırıldı");
    expect(line.className).toContain("hidden");
    expect(line.className).toContain("print:block");
    expect(read("src/app/(dashboard)/layout.tsx")).toContain("<PrintHeader />");
  });
});
