/**
 * The LedgerCard's period selector: what it asks the API for, what it says about the period, the notice for
 * future-dated rows, and the honest empty state.
 */
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { client } = vi.hoisted(() => ({ client: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/api/client", () => ({ apiClient: client }));
// The address bar is the source of truth here: the card reads it through useSearchParams.
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(window.location.search),
  usePathname: () => "/command-center",
}));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: "tr-TR", base_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));

import { LedgerCard } from "@/components/command-center/LedgerCard";

function summary(over: Record<string, unknown> = {}, period: Record<string, unknown> = {}) {
  return {
    last_upload: null,
    open_items: { receivable_cents: 100_00, payable_cents: 0, no_due_date: 0, other_currency: 0 },
    rows: 5, currency: "TRY", base_state: "confirmed", base_confirmed: true, confirm_path: "/x",
    revenue_cents: 500_000, expense_cents: 200_000, other_currencies: [], currency_totals: [],
    possible_duplicates: 0,
    period: {
      start: "2025-12", end: "2026-11", months: 12, label: "x", is_default: true,
      available_start: "2025-01", available_end: "2026-11", available_months: 12,
      future_rows: 0, future_latest: null, ...period,
    },
    months: [],
    ...over,
  };
}

function serve(make: (params: Record<string, string> | undefined) => unknown) {
  client.get.mockImplementation((url: string, cfg?: { params?: Record<string, string> }) =>
    url === "/ledger/summary"
      ? Promise.resolve({ data: { data: make(cfg?.params) } })
      : Promise.resolve({ data: { data: [] } }),
  );
}
const summaryCalls = () => client.get.mock.calls.filter((c) => c[0] === "/ledger/summary");
const wrap = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <LedgerCard />
    </QueryClientProvider>,
  );

beforeEach(() => window.history.replaceState(null, "", "/command-center"));
afterEach(() => vi.clearAllMocks());

describe("LedgerCard period", () => {
  it("asks for no parameters by default and says which months the figures cover", async () => {
    serve(() => summary());
    wrap();
    await screen.findByText("Gelir");
    expect(summaryCalls()[0]).toEqual(["/ledger/summary"]);
    expect(screen.getByRole("button", { name: "Son 12 ay" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByText(/Ara 2025 – Kas 2026 dönemi/).length).toBeGreaterThanOrEqual(3);
  });

  it("a preset sends start and end, and is written to the URL", async () => {
    serve((p) => summary({}, { start: p?.start, end: p?.end, is_default: false }));
    wrap();
    await screen.findByText("Gelir");
    await userEvent.click(screen.getByRole("button", { name: "Bu çeyrek" }));
    await waitFor(() => expect(summaryCalls().at(-1)?.[1]).toEqual({ params: { start: "2026-10", end: "2026-11" } }));
    expect(window.location.search).toBe("?donem=bu-ceyrek");
    await userEvent.click(screen.getByRole("button", { name: "Son 12 ay" }));
    expect(window.location.search).toBe("");
  });

  it("reads the period from the URL on load and keeps other query values", async () => {
    window.history.replaceState(null, "", "/command-center?x=1&donem=ozel&bas=2026-01&bit=2026-03");
    serve((p) => summary({}, { start: p?.start, end: p?.end, is_default: false }));
    wrap();
    await screen.findByText("Gelir");
    expect(summaryCalls()[0]).toEqual(["/ledger/summary", { params: { start: "2026-01", end: "2026-03" } }]);
    expect(screen.getByLabelText("Başlangıç ayı")).toHaveValue("2026-01");
    await userEvent.click(screen.getByRole("button", { name: "Bu yıl" }));
    expect(window.location.search).toBe("?x=1&donem=bu-yil");
  });

  it("an empty period is said so, with no figures drawn", async () => {
    serve((p) =>
      p
        ? summary({ rows: 0, revenue_cents: 0, expense_cents: 0 }, { start: p.start, end: p.end, months: 0, is_default: false })
        : summary(),
    );
    wrap();
    await screen.findByText("Gelir");
    await userEvent.click(screen.getByRole("button", { name: "Geçen ay" }));
    expect(await screen.findByText(/döneminde kayıt yok/)).toBeInTheDocument();
    expect(screen.queryByText("Gelir")).not.toBeInTheDocument();
  });

  it("a reversed custom range is invalid and makes no request", async () => {
    serve(() => summary());
    wrap();
    await screen.findByText("Gelir");
    await userEvent.click(screen.getByRole("button", { name: "Özel aralık" }));
    const before = summaryCalls().length;
    const start = screen.getByLabelText("Başlangıç ayı");
    await userEvent.clear(start);
    await userEvent.type(start, "2026-12");
    expect(await screen.findByText("Dönem geçerli değil")).toBeInTheDocument();
    expect(screen.queryByText("Gelir")).not.toBeInTheDocument();
    expect(summaryCalls().length).toBeLessThanOrEqual(before + 1);
    expect(summaryCalls().every((c) => !c[1] || c[1].params.start <= c[1].params.end)).toBe(true);
  });

  it("future-dated rows are announced, and one click widens the period to include them", async () => {
    serve((p) =>
      summary({}, {
        start: p?.start ?? "2025-12", end: p?.end ?? "2026-11",
        future_rows: 3, future_latest: "2027-02",
      }),
    );
    wrap();
    expect(await screen.findByText(/İleri tarihli 3 kayıt bu toplamlara dahil değil \(en geç Şub 2027\)/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Toplamlara katarak göster" }));
    await waitFor(() => expect(summaryCalls().at(-1)?.[1]).toEqual({ params: { start: "2025-12", end: "2027-02" } }));
    expect(await screen.findByText(/İleri tarihli 3 kayıt bu toplamlara dahil \(/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Toplamlara katarak göster" })).not.toBeInTheDocument();
  });

  it("a failing request says so and can be retried", async () => {
    client.get.mockImplementation((url: string) =>
      url === "/ledger/summary" ? Promise.reject(new Error("boom")) : Promise.resolve({ data: { data: [] } }),
    );
    wrap();
    expect(await screen.findByRole("alert")).toHaveTextContent("Dönem toplamları alınamadı.");
    expect(screen.getByRole("button", { name: "Yeniden dene" })).toBeInTheDocument();
  });

  describe("future-dated notice never claims more than the period provably covers", () => {
    // Today is 2026-11 (pinned). Future rows: 3 in all, the latest in 2027-03. The count is global.
    const serveFuture = () =>
      serve((p) =>
        summary({}, {
          start: p?.start ?? "2025-12", end: p?.end ?? "2026-11", is_default: !p,
          future_rows: 3, future_latest: "2027-03",
        }),
      );
    it.each([
      ["start after the current month", "bas=2027-02&bit=2027-03"],
      ["start = current month + 1, end = latest", "bas=2026-12&bit=2027-03"],
      ["end between the current month and the latest", "bas=2026-01&bit=2027-01"],
    ])("%s: partial wording, no count", async (_name, qs) => {
      window.history.replaceState(null, "", `/command-center?donem=ozel&${qs}`);
      serveFuture();
      wrap();
      expect(await screen.findByText(/bir kısmını kapsıyor olabilir/)).toBeInTheDocument();
      expect(screen.queryByText(/3 kayıt/)).not.toBeInTheDocument();
      expect(screen.queryByText(/bu toplamlara dahil/)).not.toBeInTheDocument();
    });
    it("says included, with the count, only when the period starts by now and reaches the latest", async () => {
      window.history.replaceState(null, "", "/command-center?donem=ozel&bas=2026-01&bit=2027-03");
      serveFuture();
      wrap();
      expect(await screen.findByText(/İleri tarihli 3 kayıt bu toplamlara dahil \(/)).toBeInTheDocument();
    });
    it("the widen button reaches back to the current month when the period starts after it", async () => {
      window.history.replaceState(null, "", "/command-center?donem=ozel&bas=2027-02&bit=2027-03");
      serveFuture();
      wrap();
      await userEvent.click(await screen.findByRole("button", { name: "Toplamlara katarak göster" }));
      await waitFor(() => expect(summaryCalls().at(-1)?.[1]).toEqual({ params: { start: "2026-11", end: "2027-03" } }));
    });
  });

  it("the widen button keeps an end that is later than the latest future row", async () => {
    // The chosen end (2027-12) is past the latest future row (2027-03): widening must not shrink it.
    window.history.replaceState(null, "", "/command-center?donem=ozel&bas=2027-02&bit=2027-12");
    serve((p) =>
      summary({}, { start: p?.start, end: p?.end, is_default: false, future_rows: 3, future_latest: "2027-03" }),
    );
    wrap();
    await userEvent.click(await screen.findByRole("button", { name: "Toplamlara katarak göster" }));
    await waitFor(() => expect(summaryCalls().at(-1)?.[1]).toEqual({ params: { start: "2026-11", end: "2027-12" } }));
  });

  it("a malformed month left in the field stays there, marked invalid, and changes neither the URL nor the figures", async () => {
    window.history.replaceState(null, "", "/command-center?donem=ozel&bas=2026-01&bit=2026-03");
    serve((p) => summary({ rows: 5 }, { start: p?.start, end: p?.end, is_default: false }));
    wrap();
    await screen.findByText("Gelir");
    const calls = summaryCalls().length;
    const end = screen.getByLabelText("Bitiş ayı");
    expect(end).toHaveAttribute("aria-invalid", "false");
    // Safari and desktop Firefox render type="month" as a plain text box (jsdom would sanitise the value away).
    // React 19 re-applies `type` to the node on every update, so the swap has to survive its writes:
    // the element ignores assignments to `type` and stays a text box.
    end.setAttribute("type", "text");
    Object.defineProperty(end, "type", { configurable: true, get: () => "text", set: () => {} });
    fireEvent.change(end, { target: { value: "2026-1" } });
    fireEvent.blur(end);
    expect(await screen.findByText("Dönem geçerli değil")).toBeInTheDocument();
    expect(end).toHaveValue("2026-1");
    expect(end).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Başlangıç ayı")).toHaveAttribute("aria-invalid", "false");
    expect(end.getAttribute("aria-describedby")).toContain("ledger-period-invalid");
    expect(window.location.search).toBe("?donem=ozel&bas=2026-01&bit=2026-03");
    // the figures are those of the last valid period, labelled as such
    expect(screen.getByText("Gelir")).toBeInTheDocument();
    expect(screen.getAllByText(/Oca 2026 – Mar 2026 dönemi/).length).toBeGreaterThanOrEqual(1);
    expect(summaryCalls().length).toBe(calls);
    // fixing the draft clears the message and commits
    fireEvent.change(end, { target: { value: "2026-05" } });
    await waitFor(() => expect(window.location.search).toBe("?donem=ozel&bas=2026-01&bit=2026-05"));
    expect(screen.queryByText("Dönem geçerli değil")).not.toBeInTheDocument();
    expect(end).toHaveAttribute("aria-invalid", "false");
  });

  it("marks a period that includes the current month as not over yet", async () => {
    serve(() => summary());
    wrap();
    expect((await screen.findAllByText(/ay henüz bitmedi/)).length).toBeGreaterThanOrEqual(3);
  });

  it("does not write a half-typed month to the URL or flip the card to invalid", async () => {
    window.history.replaceState(null, "", "/command-center?donem=ozel&bas=2026-01&bit=2026-03");
    serve((p) => summary({}, { start: p?.start, end: p?.end, is_default: false }));
    wrap();
    await screen.findByText("Gelir");
    const end = screen.getByLabelText("Bitiş ayı");
    expect(end).toHaveAttribute("placeholder", "YYYY-AA");
    expect(end).toHaveAttribute("pattern");
    fireEvent.change(end, { target: { value: "2026-1" } });
    expect(window.location.search).toBe("?donem=ozel&bas=2026-01&bit=2026-03");
    expect(screen.queryByText("Dönem geçerli değil")).not.toBeInTheDocument();
    fireEvent.change(end, { target: { value: "2026-05" } });
    await waitFor(() => expect(window.location.search).toBe("?donem=ozel&bas=2026-01&bit=2026-05"));
  });

  it("links the invalid-period message to the inputs", async () => {
    window.history.replaceState(null, "", "/command-center?donem=ozel&bas=2026-05&bit=2026-03");
    serve(() => summary());
    wrap();
    const msg = await screen.findByText("Dönem geçerli değil");
    const id = msg.closest("[id]")?.id;
    expect(id).toBeTruthy();
    expect(screen.getByLabelText("Başlangıç ayı").getAttribute("aria-describedby")).toContain(id);
  });

  it("follows the address bar while mounted (back/forward, a link to ?donem=…)", async () => {
    serve((p) => summary({}, { start: p?.start, end: p?.end, is_default: !p }));
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const ui = () => (
      <QueryClientProvider client={qc}>
        <LedgerCard />
      </QueryClientProvider>
    );
    const { rerender } = render(ui());
    await screen.findByText("Gelir");
    window.history.replaceState(null, "", "/command-center?donem=bu-yil");
    rerender(ui());
    await waitFor(() => expect(screen.getByRole("button", { name: "Bu yıl" })).toHaveAttribute("aria-pressed", "true"));
    await waitFor(() => expect(summaryCalls().at(-1)?.[1]).toEqual({ params: { start: "2026-01", end: "2026-11" } }));
  });
});

describe("a revenue the records cannot tell from a double count is missing, never 0", () => {
  const masked = { revenue_cents: null, expense_cents: null, profit_overlap: true };

  it("no currency chosen: each currency's block says the figure is not calculated, not ₺0", async () => {
    serve(() =>
      summary({
        currency: null, base_state: "ambiguous", base_confirmed: false, revenue_cents: null, expense_cents: null,
        currency_totals: [{ currency: "TRY", ...masked, cash_in_cents: 12_527_005_0, cash_out_cents: 0, rows: 27 }],
      }),
    );
    wrap();
    const block = await screen.findByTestId("per-currency-totals");
    expect(block).toHaveTextContent("Gelir: Hesaplanmadı");
    expect(block).toHaveTextContent("Gider: Hesaplanmadı");
    expect(block).not.toHaveTextContent("₺0");
  });

  it("currency confirmed: the headline revenue and expense say so", async () => {
    serve(() => summary({ revenue_cents: null, expense_cents: null, profit_overlap: [{ currency: "TRY", counterparty: "X" }] }));
    wrap();
    const missing = await screen.findAllByText(/Hesaplanmadı: aynı müşterinin açık faturası/);
    expect(missing).toHaveLength(2);
    for (const el of missing) expect(el.closest("div")).not.toHaveTextContent(/₺0(?![\d.,])/);
  });

  it("another currency with a masked revenue is listed as not calculated, not left out", async () => {
    serve(() =>
      summary({ other_currencies: [{ currency: "USD", ...masked, cash_in_cents: 100, cash_out_cents: 0, rows: 3 }] }),
    );
    wrap();
    const lines = await screen.findByTestId("other-currency-lines");
    expect(lines).toHaveTextContent("USD: gelir ve gider hesaplanmadı");
  });
});
