/**
 * /bu-hafta: each section loads, fails and empties on its own. The radar failing must not blank the
 * briefing or the waiting list, and a failing waiting list must not read as "nothing waits".
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getCashRadar = vi.fn();
const getMondayBriefing = vi.fn();
const getPossibleDuplicates = vi.fn();
const getProposedSettlements = vi.fn();
const listHeldAnalyses = vi.fn();
const listHeldRows = vi.fn();
const listPlanChanges = vi.fn();
const getReviewQueue = vi.fn();
const listAccountQuestions = vi.fn();
const getReceivableChases = vi.fn();
const markReceivableChased = vi.fn();
const undoReceivableChase = vi.fn();
const respondToMondayBriefing = vi.fn();
const getCekSenet = vi.fn();

vi.mock("@/lib/api/ledger", () => ({
  getCashRadar: (...a: unknown[]) => getCashRadar(...a),
  getPossibleDuplicates: (...a: unknown[]) => getPossibleDuplicates(...a),
  getProposedSettlements: (...a: unknown[]) => getProposedSettlements(...a),
}));
vi.mock("@/lib/api/briefing", () => ({
  getMondayBriefing: (...a: unknown[]) => getMondayBriefing(...a),
  respondToMondayBriefing: (...a: unknown[]) => respondToMondayBriefing(...a),
}));
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: (...a: unknown[]) => getReceivableChases(...a),
  markReceivableChased: (...a: unknown[]) => markReceivableChased(...a),
  undoReceivableChase: (...a: unknown[]) => undoReceivableChase(...a),
}));
vi.mock("@/lib/api/cek-senet", () => ({ getCekSenet: (...a: unknown[]) => getCekSenet(...a) }));
vi.mock("@/lib/api/heldAnalyses", () => ({ listHeldAnalyses: (...a: unknown[]) => listHeldAnalyses(...a) }));
vi.mock("@/lib/api/heldRows", () => ({ listHeldRows: (...a: unknown[]) => listHeldRows(...a) }));
vi.mock("@/lib/api/planChanges", () => ({ listPlanChanges: (...a: unknown[]) => listPlanChanges(...a) }));
vi.mock("@/lib/api/agentReview", () => ({ getReviewQueue: (...a: unknown[]) => getReviewQueue(...a) }));
vi.mock("@/lib/api/accountQuestions", () => ({ listAccountQuestions: (...a: unknown[]) => listAccountQuestions(...a) }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test", locale: "tr-TR", base_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, hasTrPack: true, focusMode: false, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import BuHaftaPage from "@/app/(dashboard)/bu-hafta/page";
import { noBasis, openingCashFixture } from "./dashboard-mocks";

const week = (n: number, over: Record<string, unknown> = {}) => ({
  week: n, start_date: "2025-01-06", end_date: "2025-01-12", inflow_cents: 0, outflow_cents: 0, net_cents: 0, end_balance_cents: 0,
  receivables: [], payables: [], inflow_basis: noBasis, outflow_basis: noBasis, ...over,
});
const radar = (over: Record<string, unknown> = {}) => ({
  anchor_date: "2025-01-10", currency: "TRY", starting_cash_cents: 100_000_00, starting_cash_as_of: "2025-01-09", opening_cash: openingCashFixture,
  weeks: [week(1)], shortfall: null, overdue_receivables: [], overdue_payables_cents: 0, undated_receivables_cents: 0,
  undated_payables_cents: 0, beyond_horizon_cents: 0, other_currency_items: 0, other_currency_totals: [], other_currency_balances: [],
  unproven_statements: [], not_included: [], runway: null, ...over,
});
const briefing = (over: Record<string, unknown> = {}) => ({
  state: "computed", action_type: "none", action_title: "", action_detail: "", sentence_action: "", upload_path: null, ledger_update: null,
  week_start: "2025-01-06", fingerprint: "f", ...over,
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><BuHaftaPage /></QueryClientProvider>);
}
const section = (name: string) => screen.getByRole("region", { name });

beforeEach(() => {
  for (const f of [getCashRadar, getMondayBriefing, getPossibleDuplicates, getProposedSettlements, listHeldAnalyses, listHeldRows, getReviewQueue]) {
    f.mockReset();
  }
  getPossibleDuplicates.mockResolvedValue([]);
  getProposedSettlements.mockResolvedValue([]);
  listHeldAnalyses.mockResolvedValue([]);
  listHeldRows.mockResolvedValue([]);
  getReviewQueue.mockResolvedValue([]);
  getReceivableChases.mockReset().mockResolvedValue({ can_mark: true, marks: [] });
  markReceivableChased.mockReset();
  undoReceivableChase.mockReset();
  respondToMondayBriefing.mockReset();
  getCekSenet.mockReset().mockResolvedValue({ today: "2025-01-10", can_edit: true, items: [], totals: [] });
  listPlanChanges.mockReset().mockResolvedValue({ changes: [] });
  listAccountQuestions.mockReset().mockResolvedValue({ questions: [] });
});

describe("Bu hafta", () => {
  it("one line counts the cheques and notes due this week, and says when it cannot", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(briefing());
    getCekSenet.mockResolvedValue({
      today: "2025-01-10", can_edit: true, totals: [],
      items: [
        { id: "a", group: "this_week", status: "not_due" }, { id: "b", group: "this_week", status: "due_today" },
        { id: "c", group: "this_week", status: "matched" }, { id: "d", group: "overdue", status: "overdue_unmatched" },
      ],
    });
    const first = show();
    expect(await screen.findByText("Bu hafta vadesi gelen çek/senet: 2 adet")).toBeTruthy();
    first.unmount();
    getCekSenet.mockRejectedValue(new Error("boom"));
    show();
    expect(await screen.findByText("Çek/senet bilgisi okunamadı.")).toBeTruthy();
  });

  it("empty week: each section says so in plain words and the waiting section is hidden", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    expect(await screen.findByText("Tarihi belli ödeme yok.")).toBeTruthy();
    expect(screen.getByText("Açık fatura yok.")).toBeTruthy();
    expect(screen.getByText("Bu hafta için yanıtlanacak bir iş yok.")).toBeTruthy();
    expect(screen.getByText("Hesaba katılmayan bir kalem yok.")).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("region", { name: "Sizi bekleyenler" })).toBeNull());
  });

  it("no statement: says the balance is unknown and links to /baglan", async () => {
    getCashRadar.mockResolvedValue(radar({ starting_cash_cents: null, starting_cash_as_of: null, opening_cash: null }));
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    expect(await screen.findByText("Banka bakiyesi bilinmiyor")).toBeTruthy();
    const link = within(section("Nakit durumu")).getByText("Banka ekstresi yükle");
    expect(link.closest("a")?.getAttribute("href")).toBe("/baglan");
  });

  it("radar failing: its sections fail with a retry, the briefing and the waiting list still show", async () => {
    getCashRadar.mockRejectedValue(new Error("boom"));
    getMondayBriefing.mockResolvedValue(briefing({ action_type: "pay", action_title: "Kira ödemesini öne al", action_detail: "Cuma günü hesap yeter." }));
    listHeldRows.mockResolvedValue([{ id: "h1" }]);
    show();
    expect(await screen.findByText("Kira ödemesini öne al")).toBeTruthy();
    expect(screen.getByText("Yaptım")).toBeTruthy();
    await waitFor(() => expect(screen.getAllByText("Bu bölüm yüklenemedi").length).toBe(4));
    expect(within(section("Sizi bekleyenler")).getByText("İncelenecek kayıtlar")).toBeTruthy();
    getCashRadar.mockResolvedValue(radar());
    fireEvent.click(within(section("Nakit durumu")).getByText("Yeniden dene"));
    await waitFor(() => expect(screen.queryAllByText("Bu bölüm yüklenemedi").length).toBe(0));
  });

  it("a waiting list that cannot be read is not 'nothing waits'", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(briefing());
    getReviewQueue.mockRejectedValue(new Error("403"));
    show();
    expect(await within(await screen.findByRole("region", { name: "Sizi bekleyenler" })).findByText("Bu bölüm yüklenemedi")).toBeTruthy();
  });

  it("lists payables, overdue receivables with days late, and other currencies on their own lines", async () => {
    const it1 = { id: "a", counterparty: "Tedarikçi A", description: null, amount_cents: 2_500_00, due_date: "2025-01-11", expected_date: "2025-01-11", delay_days: 0, is_overdue: false, instrument: "invoice", rescheduled: false, basis: "known", basis_reason: "document_due_date", basis_inputs: {} };
    getCashRadar.mockResolvedValue(radar({
      weeks: [week(1, { payables: [it1] })],
      overdue_receivables: [{ ...it1, id: "b", counterparty: "Müşteri B", due_date: "2025-01-05", expected_date: "2025-01-05", is_overdue: true }],
      other_currency_items: 1,
      other_currency_totals: [{ currency: "USD", count: 1, receivable_cents: 1_000_00, payable_cents: 0, recurring_payable_cents: 0, tax_payable_cents: 0 }],
    }));
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    expect(await within(await screen.findByRole("region", { name: "Bu hafta ödenecekler" })).findByText("Tedarikçi A")).toBeTruthy();
    const recv = section("Bu hafta tahsil edilecekler");
    expect(within(recv).getByText("Müşteri B")).toBeTruthy();
    expect(recv.textContent).toContain("5 gün gecikmiş");
    const other = section("Hesaba katılmayanlar");
    expect(other.textContent).toContain("USD");
    expect(other.textContent).toContain("Alacak");
  });

  const lateItem = (id: string, who: string, due: string | null, cents = 1_000_00) => ({
    id, counterparty: who, description: null, amount_cents: cents, due_date: due, expected_date: "2025-01-01", delay_days: 0,
    is_overdue: true, instrument: "invoice", rescheduled: false, basis: "known", basis_reason: "document_due_date", basis_inputs: {},
  });
  const ageingRadar = () => radar({
    overdue_receivables: [lateItem("r1", "Müşteri Bir", "2025-01-05"), lateItem("r2", "Müşteri İki", "2024-12-01", 2_000_00), lateItem("r3", "Müşteri Üç", "2024-09-01", 4_000_00)],
    undated_receivables_cents: 750_00,
  });

  it("groups overdue receivables by how late, each with count, total, due date and days late; undated money is its own group", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    await within(recv).findByText("Müşteri Bir");
    const text = recv.textContent ?? "";
    expect(text).toContain("1–30 gün gecikmiş · 1 fatura");
    expect(text).toContain("31–60 gün gecikmiş · 1 fatura");
    expect(text).toContain("60 günden fazla gecikmiş · 1 fatura");
    expect(text).toContain("5 gün gecikmiş");
    expect(text).toContain("40 gün gecikmiş");
    expect(text).toContain("Vade 5 Ocak");
    expect(text).toContain("Vadesi bilinmiyor");
    expect(within(recv).getByText("Vadesi bilinmiyor").closest("div")?.textContent).toContain("750");
    expect(within(recv).queryByText("Müşteri Dört")).toBeNull();
  });

  it("marks a receivable as chased, says it is the owner's statement, and undoes it; the radar is not asked again", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    markReceivableChased.mockImplementation(async () => {
      getReceivableChases.mockResolvedValue({ can_mark: true, marks: [{ open_item_id: "r1", chased_on: "2024-12-12", note: "Salı aradım" }] });
      return { open_item_id: "r1", chased_on: "2024-12-12", note: "Salı aradım" };
    });
    undoReceivableChase.mockImplementation(async () => {
      getReceivableChases.mockResolvedValue({ can_mark: true, marks: [] });
    });
    show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    await within(recv).findByText("Müşteri Bir");
    const radarCalls = getCashRadar.mock.calls.length;
    const buttons = await within(recv).findAllByText("Aradım / hatırlattım");
    expect(buttons).toHaveLength(3);
    fireEvent.click(buttons[0]);
    fireEvent.change(within(recv).getByLabelText("Kısa not (isteğe bağlı)"), { target: { value: "Salı aradım" } });
    fireEvent.click(within(recv).getByText("Kaydet"));
    expect(await within(recv).findByText("Hatırlatıldı: 12 Aralık")).toBeTruthy();
    expect(markReceivableChased).toHaveBeenCalledWith("r1", "Salı aradım");
    expect(recv.textContent).toContain("Salı aradım");
    expect(recv.textContent).toContain("Sizin beyanınız; ödeme alındığı anlamına gelmez");
    expect(getCashRadar.mock.calls.length).toBe(radarCalls);
    fireEvent.click(within(recv).getByText("Geri al"));
    await waitFor(() => expect(within(recv).queryByText("Hatırlatıldı: 12 Aralık")).toBeNull());
    expect(undoReceivableChase).toHaveBeenCalledWith("r1");
    expect(getCashRadar.mock.calls.length).toBe(radarCalls);
  });

  it("a mark that cannot be saved says so and leaves the row unmarked and the button usable", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    markReceivableChased.mockRejectedValue(new Error("500"));
    show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    fireEvent.click((await within(recv).findAllByText("Aradım / hatırlattım"))[0]);
    fireEvent.click(within(recv).getByText("Kaydet"));
    expect(await within(recv).findByText("İşaret kaydedilemedi. Yeniden deneyin.")).toBeTruthy();
    expect(recv.textContent).not.toContain("Hatırlatıldı:");
    expect((within(recv).getByText("Kaydet") as HTMLButtonElement).disabled).toBe(false);
  });

  it("someone who may not mark sees no buttons; marks that cannot be loaded are said, not hidden", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    getReceivableChases.mockResolvedValue({ can_mark: false, marks: [] });
    const first = show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    await within(recv).findByText("Müşteri Bir");
    expect(within(recv).queryByText("Aradım / hatırlattım")).toBeNull();
    first.unmount();
    getReceivableChases.mockRejectedValue(new Error("boom"));
    show();
    expect(await screen.findByText(/Hatırlatma işaretleri yüklenemedi/)).toBeTruthy();
  });

  it("a briefing that cannot load says so with a retry; a failed answer is said beside the buttons and nothing is shown as saved", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockRejectedValueOnce(new Error("boom"));
    const first = show();
    const sect = await screen.findByRole("region", { name: "Bu haftanın işi" });
    expect(await within(sect).findByText("Bu bölüm yüklenemedi")).toBeTruthy();
    first.unmount();

    getMondayBriefing.mockResolvedValue(briefing({ action_type: "pay", action_title: "Kira ödemesini öne al", action_detail: "x" }));
    respondToMondayBriefing.mockRejectedValue(new Error("sunucu yanıt vermedi"));
    show();
    fireEvent.click(await screen.findByText("Yaptım"));
    expect(await screen.findByText(/Yanıt kaydedilemedi/)).toBeTruthy();
    expect(screen.queryByText("Yanıtınız kaydedildi.")).toBeNull();
    for (const label of ["Yaptım", "Ertele", "Gerek yok"]) {
      expect((screen.getByText(label) as HTMLButtonElement).disabled).toBe(false);
    }
  });
});
