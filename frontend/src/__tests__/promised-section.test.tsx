/**
 * "Söz verilen tahsilatlar" on /bu-hafta: three groups from the briefing's own payload, each line with its chase
 * action, totals per currency, an honest one-line empty state, and nothing at all for a read-only member.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getMondayBriefing = vi.fn();
const getReceivableChases = vi.fn();
const getCashRadar = vi.fn();

vi.mock("@/lib/api/ledger", () => ({ getCashRadar: (...a: unknown[]) => getCashRadar(...a) }));
vi.mock("@/lib/api/briefing", () => ({ getMondayBriefing: (...a: unknown[]) => getMondayBriefing(...a) }));
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: (...a: unknown[]) => getReceivableChases(...a),
  markReceivableChased: vi.fn(),
  undoReceivableChase: vi.fn(),
}));
vi.mock("@/components/bulten/BriefingAnswer", () => ({ BriefingAnswer: () => null }));
vi.mock("@/components/approvals/WaitingSummary", () => ({ WaitingSummary: () => null }));
vi.mock("@/hooks/useWaitingCounts", () => ({ useWaitingCounts: () => ({ loading: false, failed: false, total: 0, retry: () => {} }) }));
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true }) }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({ org: { org_id: "o", name: "T", locale: "tr-TR", base_currency: "TRY" }, locale: "tr-TR", baseCurrency: "TRY" }),
}));

import { PromisedSection } from "@/components/bu-hafta/PromisedSection";

const item = (over: Record<string, unknown>) => ({
  open_item_id: "i1", counterparty: "Acme AŞ", amount_cents: 1_250_00, currency: "USD", promised_on: "2026-12-17",
  recorded_on: "2026-12-10", recorded_by: "Ayşe", moved: 0, matched_on: null, days_since_promise: null, path: "/bu-hafta#soz-i1", ...over,
});
const group = (items: unknown[], totals: unknown[] = []) => ({ items, totals });
const promises = (over: Record<string, unknown> = {}) => ({
  week_start: "2026-12-15", week_end: "2026-12-21", previous_week_start: "2026-12-08", is_empty: false,
  this_week: group([]), broken: group([]), kept: group([]), ...over,
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><PromisedSection /></QueryClientProvider>);
}

beforeEach(() => {
  getMondayBriefing.mockReset();
  getCashRadar.mockReset().mockResolvedValue({ anchor_date: "2026-12-15", currency: "TRY" });
  getReceivableChases.mockReset().mockResolvedValue({ can_mark: true, marks: [], customer_delays: [] });
});

describe("Söz verilen tahsilatlar", () => {
  it("shows the three groups with dates, moves and per-currency totals, and the chase action on open lines", async () => {
    getMondayBriefing.mockResolvedValue({
      promises: promises({
        this_week: group([item({}), item({ open_item_id: "i2", counterparty: "Beta Ltd", amount_cents: 400_00, currency: "TRY", moved: 2 })], [
          { currency: "TRY", count: 1, amount_cents: 400_00 }, { currency: "USD", count: 1, amount_cents: 1_250_00 }]),
        broken: group([item({ open_item_id: "i3", counterparty: "Gamma AŞ", promised_on: "2026-12-10", days_since_promise: 5 })]),
        kept: group([item({ open_item_id: "i4", counterparty: "Delta AŞ", promised_on: "2026-12-10", matched_on: "2026-12-09" })]),
      }),
    });
    show();
    const mine = await screen.findByTestId("promised-this_week");
    expect(within(mine).getByText("Acme AŞ")).toBeTruthy();
    expect(within(mine).getByText(/Söz tarihi 2 kez değişti/)).toBeTruthy();
    expect(within(mine).getAllByText(/Kaydeden: Ayşe/).length).toBe(2);
    // Totals are kept apart by currency, never one figure.
    const total = within(mine).getByText("Toplam").parentElement as HTMLElement;
    expect(total.textContent).toMatch(/400/);
    expect(total.textContent).toMatch(/1\.250/);
    expect(within(screen.getByTestId("promised-broken")).getByText(/Üzerinden 5 gün geçti/)).toBeTruthy();
    const kept = screen.getByTestId("promised-kept");
    expect(within(kept).getByText(/Söz verilen tarih: .*Bankada eşleşen ödeme: /)).toBeTruthy();
    // The chase action sits on open lines, not on the paid one; each line is where the e-mail link lands.
    expect((await within(mine).findAllByText("Aradım / hatırlattım")).length).toBe(2);
    expect(within(kept).queryByText("Aradım / hatırlattım")).toBeNull();
    expect(document.getElementById("soz-i1")).not.toBeNull();
  });

  it("with nothing recorded says so in one line", async () => {
    getMondayBriefing.mockResolvedValue({ promises: promises({ is_empty: true }) });
    show();
    expect(await screen.findByText("Bu hafta ve geçen hafta için kayıtlı bir tahsilat sözü yok.")).toBeTruthy();
  });

  it("draws nothing when the briefing carries no section (a read-only member)", async () => {
    getMondayBriefing.mockResolvedValue({ promises: null });
    const view = show();
    await vi.waitFor(() => expect(getMondayBriefing).toHaveBeenCalled());
    await vi.waitFor(() => expect(view.container.querySelector("section")).toBeNull());
  });

  it("a briefing that cannot load says so with a retry, not an empty week", async () => {
    getMondayBriefing.mockRejectedValue(new Error("boom"));
    show();
    expect(await screen.findByText("Bu bölüm yüklenemedi")).toBeTruthy();
    expect(screen.queryByText("Bu hafta ve geçen hafta için kayıtlı bir tahsilat sözü yok.")).toBeNull();
  });
});
