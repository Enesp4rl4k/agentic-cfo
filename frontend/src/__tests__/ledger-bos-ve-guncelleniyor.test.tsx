/**
 * Pilot audit findings 2 and 9, the page side.
 *
 * 2: a company with nothing in the ledger gets no badge, no recommended action and no answer buttons, and is told
 *    what to upload. 9: while an upload's rows are still being written to the ledger the pages say so (and not
 *    "no balance"), a stuck write says it is stuck, and the readers are asked again once the write is done.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getCashRadar = vi.fn();
const getMondayBriefing = vi.fn();
vi.mock("@/lib/api/ledger", () => ({
  getAssumedSettlements: vi.fn().mockResolvedValue([]),
  undoSettlement: vi.fn(),
  getCashRadar: (...a: unknown[]) => getCashRadar(...a),
  getMondayBriefing: (...a: unknown[]) => getMondayBriefing(...a),
  respondToMondayBriefing: vi.fn(),
}));
vi.mock("@/lib/api/briefing", () => ({
  getMondayBriefing: (...a: unknown[]) => getMondayBriefing(...a),
  respondToMondayBriefing: vi.fn(),
}));
const getJobStatus = vi.fn();
vi.mock("@/lib/api/cfo", async (orig) => ({ ...(await orig<object>()), getJobStatus: (...a: unknown[]) => getJobStatus(...a) }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) =>
    React.createElement("a", { href, ...rest }, children),
}));

import NakitRadariPage from "@/app/(dashboard)/nakit-radari/page";
import { useJobStatus } from "@/hooks/useCFO";
import { noBasis } from "./dashboard-mocks";

const emptyRadar = (over: Record<string, unknown> = {}) => ({
  anchor_date: "2025-01-01",
  starting_cash_cents: null,
  starting_cash_as_of: null,
  opening_cash: null,
  weeks: [{ week: 1, start_date: "2025-01-01", end_date: "2025-01-07", inflow_cents: 0, outflow_cents: 0, net_cents: 0,
    end_balance_cents: 0, receivables: [], payables: [], inflow_basis: noBasis, outflow_basis: noBasis }],
  shortfall: null,
  overdue_receivables: [],
  overdue_payables_cents: 0,
  undated_receivables_cents: 0,
  undated_payables_cents: 0,
  beyond_horizon_cents: 0,
  other_currency_items: 0,
  not_included: [],
  other_currency_balances: [],
  unproven_statements: [],
  runway: null,
  ledger_update: null,
  ...over,
});

const noDataBriefing = (over: Record<string, unknown> = {}) => ({
  briefing_id: "b1", org_id: "o1", week_start: "2025-01-01", fingerprint: "fp",
  has_data: false, balance_known: false, verified: true, state: "no_data", upload_path: "/baglan",
  action_type: "none", action_title: "", action_detail: "", action_amount_cents: 0,
  full_text: "Bülten hazırlanamadı: şirketiniz için henüz veri yok. Başlamak için son banka ekstrenizi ve açık faturalarınızı yükleyin.",
  ledger_update: null,
  ...over,
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <NakitRadariPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  getCashRadar.mockReset();
  getMondayBriefing.mockReset();
  getJobStatus.mockReset();
});

describe("a company with no data (finding 2)", () => {
  it("shows no badge, no recommended action and no answer buttons, and says what to upload", async () => {
    getCashRadar.mockResolvedValue(emptyRadar());
    getMondayBriefing.mockResolvedValue(noDataBriefing());
    show();
    expect(await screen.findByText(/şirketiniz için henüz veri yok/)).toBeTruthy();
    expect(screen.queryByText("Banka bakiyesi ekstreyle doğrulandı")).toBeNull();
    expect(screen.queryByText("Önerilen Aksiyon")).toBeNull();
    for (const name of ["Yaptım", "Ertele", "Gerek yok"]) expect(screen.queryByRole("button", { name })).toBeNull();
    expect(screen.queryByText(/dengeli/i)).toBeNull();
    expect(screen.getAllByRole("link", { name: "Banka ekstresi yükle" })[0].getAttribute("href")).toBe("/baglan");
  });

  it("shows the badge and the buttons only for a computed briefing with an action", async () => {
    getCashRadar.mockResolvedValue(emptyRadar({ starting_cash_cents: 100_000_00 }));
    getMondayBriefing.mockResolvedValue(noDataBriefing({
      has_data: true, balance_known: true, state: "computed", action_type: "monitor", action_title: "Nakit takibi",
      action_detail: "Radardaki kalemlerle bu hafta nakit açığı görünmüyor.", full_text: "Metin.", upload_path: null,
    }));
    show();
    expect(await screen.findByText("Banka bakiyesi ekstreyle doğrulandı")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Yaptım" })).toBeTruthy();
  });

  it("gives no badge when the balance is unknown even though there are items", async () => {
    getCashRadar.mockResolvedValue(emptyRadar());
    getMondayBriefing.mockResolvedValue(noDataBriefing({ has_data: true, balance_known: false, state: "no_balance", full_text: "Bakiye bilinmiyor." }));
    show();
    expect(await screen.findByText("Bakiye bilinmiyor.")).toBeTruthy();
    expect(screen.queryByText("Banka bakiyesi ekstreyle doğrulandı")).toBeNull();
    expect(screen.queryByRole("button", { name: "Yaptım" })).toBeNull();
  });
});

describe("the ledger is still being written (finding 9)", () => {
  it("says the ledger is updating instead of 'no balance' while the write runs", async () => {
    getCashRadar.mockResolvedValue(emptyRadar({ ledger_update: "guncelleniyor" }));
    getMondayBriefing.mockResolvedValue(noDataBriefing({ state: "ledger_updating", ledger_update: "guncelleniyor" }));
    show();
    expect(await screen.findByText("Defter güncelleniyor…")).toBeTruthy();
    expect(screen.queryByText(/başlangıç bakiyeniz bilinmiyor/i)).toBeNull();
    expect(screen.queryByText("Henüz açık fatura ya da banka bakiyesi yok.")).toBeNull();
  });

  it("does not wait for ever on a write that is stuck", async () => {
    getCashRadar.mockResolvedValue(emptyRadar({ ledger_update: "takildi" }));
    getMondayBriefing.mockResolvedValue(noDataBriefing());
    show();
    expect(await screen.findByText("Defter güncellemesi beklenenden uzun sürüyor")).toBeTruthy();
    expect(screen.queryByText("Defter güncelleniyor…")).toBeNull();
  });
});

describe("the job status keeps polling until the ledger holds the upload", () => {
  const wrapper = (client: QueryClient) =>
    function W({ children }: { children: React.ReactNode }) {
      return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    };

  it("reads a missing ledger_pending as false: nothing to wait for", async () => {
    getJobStatus.mockResolvedValue({ job_id: "j", status: "completed" });
    const client = new QueryClient();
    const spy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useJobStatus("j"), { wrapper: wrapper(client) });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(spy).not.toHaveBeenCalled();
  });

  it("refreshes the radar, the briefing and the summary when ledger_pending turns false", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      getJobStatus.mockResolvedValueOnce({ job_id: "j", status: "completed", ledger_pending: true });
      getJobStatus.mockResolvedValue({ job_id: "j", status: "completed", ledger_pending: false });
      const client = new QueryClient();
      const spy = vi.spyOn(client, "invalidateQueries");
      const { result } = renderHook(() => useJobStatus("j"), { wrapper: wrapper(client) });
      await waitFor(() => expect(result.current.data?.ledger_pending).toBe(true));
      expect(spy).not.toHaveBeenCalled();
      await act(async () => { await vi.advanceTimersByTimeAsync(2_100); });
      await waitFor(() => expect(result.current.data?.ledger_pending).toBe(false));
      const keys = spy.mock.calls.map((c) => JSON.stringify((c[0] as { queryKey: unknown }).queryKey));
      expect(keys).toEqual(expect.arrayContaining(['["cash-radar"]', '["monday-briefing"]', '["ledger-summary"]']));
    } finally {
      vi.useRealTimers();
    }
  });
});
