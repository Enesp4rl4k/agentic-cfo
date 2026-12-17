/**
 * /bu-hafta: each section loads, fails and empties on its own. The radar failing must not blank the
 * briefing or the waiting list, and a failing waiting list must not read as "nothing waits".
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getCashRadar = vi.fn();
const getAssumedSettlements = vi.fn();
const undoSettlement = vi.fn();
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
const getWeeklyChange = vi.fn();
const getReminderCustomers = vi.fn();

vi.mock("@/lib/api/ledger", () => ({
  getCashRadar: (...a: unknown[]) => getCashRadar(...a),
  getPossibleDuplicates: (...a: unknown[]) => getPossibleDuplicates(...a),
  getProposedSettlements: (...a: unknown[]) => getProposedSettlements(...a),
  getAssumedSettlements: (...a: unknown[]) => getAssumedSettlements(...a),
  undoSettlement: (...a: unknown[]) => undoSettlement(...a),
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
// The reminder-draft customers are a section of their own; without this mock the real client would call the network and fail at a random moment.
vi.mock("@/lib/api/reminder-drafts", () => ({ getReminderCustomers: (...a: unknown[]) => getReminderCustomers(...a) }));
vi.mock("@/lib/api/cek-senet", () => ({ getCekSenet: (...a: unknown[]) => getCekSenet(...a) }));
vi.mock("@/lib/api/heldAnalyses", () => ({ listHeldAnalyses: (...a: unknown[]) => listHeldAnalyses(...a) }));
vi.mock("@/lib/api/heldRows", () => ({ listHeldRows: (...a: unknown[]) => listHeldRows(...a) }));
vi.mock("@/lib/api/planChanges", () => ({ listPlanChanges: (...a: unknown[]) => listPlanChanges(...a) }));
vi.mock("@/lib/api/agentReview", () => ({ getReviewQueue: (...a: unknown[]) => getReviewQueue(...a) }));
vi.mock("@/lib/api/accountQuestions", () => ({ listAccountQuestions: (...a: unknown[]) => listAccountQuestions(...a) }));
vi.mock("@/lib/api/weekly-change", () => ({ getWeeklyChange: (...a: unknown[]) => getWeeklyChange(...a) }));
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
const NO_STORED_PICTURE = { week_start: "2026-12-14", as_of: "2026-12-14", previous: { available: false, sentence: "Geçen hafta için kayıtlı bir özet yok" }, rows: null };
const section = (name: string) => screen.getByRole("region", { name });

beforeEach(() => {
  for (const f of [getCashRadar, getMondayBriefing, getPossibleDuplicates, getProposedSettlements, listHeldAnalyses, listHeldRows, getReviewQueue]) {
    f.mockReset();
  }
  getPossibleDuplicates.mockResolvedValue([]);
  getProposedSettlements.mockResolvedValue([]);
  getAssumedSettlements.mockReset().mockResolvedValue([]);
  undoSettlement.mockReset().mockResolvedValue(undefined);
  listHeldAnalyses.mockResolvedValue([]);
  listHeldRows.mockResolvedValue([]);
  getReviewQueue.mockResolvedValue([]);
  getReceivableChases.mockReset().mockResolvedValue({ can_mark: true, marks: [], customer_delays: [] });
  markReceivableChased.mockReset();
  undoReceivableChase.mockReset();
  respondToMondayBriefing.mockReset();
  getCekSenet.mockReset().mockResolvedValue({ today: "2025-01-10", can_edit: true, items: [], totals: [] });
  listPlanChanges.mockReset().mockResolvedValue({ changes: [] });
  listAccountQuestions.mockReset().mockResolvedValue({ questions: [] });
  getReminderCustomers.mockReset().mockResolvedValue([]);
  getWeeklyChange.mockReset().mockResolvedValue(NO_STORED_PICTURE); // a section of its own; the real client would fail at a random moment
});

describe("Bu hafta", () => {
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

  it("states the call order in one line and sorts a group by it: the largest amount first, then the most days late", async () => {
    getCashRadar.mockResolvedValue(radar({
      overdue_receivables: [lateItem("a", "Küçük Büfe", "2025-01-05", 1_000_00), lateItem("b", "Örnek Market", "2025-01-02", 9_000_00), lateItem("c", "Restoran", "2025-01-02", 1_000_00)],
    }));
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    await within(recv).findByText("Örnek Market");
    expect(within(recv).getByTestId("overdue-order-rule").textContent).toBe("Her grupta arama sırası: önce en büyük tutar, eşitse en çok gün geciken.");
    const text = recv.textContent ?? "";
    expect(text.indexOf("Örnek Market")).toBeLessThan(text.indexOf("Restoran"));
    expect(text.indexOf("Restoran")).toBeLessThan(text.indexOf("Küçük Büfe"));
  });

  it("marks a receivable as chased, says it is the owner's statement, and undoes it; the radar is not asked again", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    markReceivableChased.mockImplementation(async () => {
      const saved = { open_item_id: "r1", chased_on: "2024-12-12", note: "Salı aradım", promised_on: null, matched_on: null, history: [] };
      getReceivableChases.mockResolvedValue({ can_mark: true, marks: [saved], customer_delays: [] });
      return saved;
    });
    undoReceivableChase.mockImplementation(async () => {
      getReceivableChases.mockResolvedValue({ can_mark: true, marks: [], customer_delays: [] });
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
    expect(await within(recv).findByText("Arandı: 12 Aralık")).toBeTruthy();
    expect(markReceivableChased).toHaveBeenCalledWith("r1", "Salı aradım", null);
    expect(recv.textContent).toContain("Salı aradım");
    expect(recv.textContent).toContain("Sizin beyanınız; ödeme alındığı anlamına gelmez");
    expect(getCashRadar.mock.calls.length).toBe(radarCalls);
    fireEvent.click(within(recv).getByText("Geri al"));
    await waitFor(() => expect(within(recv).queryByText("Arandı: 12 Aralık")).toBeNull());
    expect(undoReceivableChase).toHaveBeenCalledWith("r1");
    expect(getCashRadar.mock.calls.length).toBe(radarCalls);
  });

  const stated = (over: Record<string, unknown> = {}) => ({
    open_item_id: "r1", chased_on: "2025-01-02", note: null, promised_on: "2025-01-03", matched_on: null, history: [], ...over,
  });

  it("shows the call and the promised day on the row, and says a passed promise as a plain fact", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    getReceivableChases.mockResolvedValue({ can_mark: true, marks: [stated()], customer_delays: [] });
    show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    await within(recv).findByText("Müşteri Bir");
    expect(recv.textContent).toContain("Arandı: 2 Ocak · Söz: 3 Ocak");
    expect(recv.textContent).toContain("Söz verilen tarih geçti (");
    expect(recv.textContent).not.toContain("Ödeme eşleşti");
  });

  it("a confirmed match after the statement replaces the passed-promise line", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    getReceivableChases.mockResolvedValue({ can_mark: true, marks: [stated({ matched_on: "2025-01-04" })], customer_delays: [] });
    show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    expect(await within(recv).findByText("Ödeme eşleşti (4 Ocak)")).toBeTruthy();
    expect(recv.textContent).not.toContain("Söz verilen tarih geçti");
  });

  it("a promise still ahead says neither passed nor matched", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    getReceivableChases.mockResolvedValue({ can_mark: true, marks: [stated({ promised_on: "2099-01-01" })], customer_delays: [] });
    show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    await within(recv).findByText(/Söz: 1 Ocak/);
    expect(recv.textContent).not.toContain("Söz verilen tarih geçti");
  });

  it("the history of calls and promises expands, and the sort puts passed promises first", async () => {
    getCashRadar.mockResolvedValue(radar({ overdue_receivables: [lateItem("r1", "Müşteri Bir", "2025-01-05"), lateItem("r4", "Müşteri Dört", "2025-01-07")] }));
    getMondayBriefing.mockResolvedValue(briefing());
    const history = [
      { kind: "chased", on: "2024-12-20", promised_on: "2024-12-27", note: "ilk görüşme" },
      { kind: "chased", on: "2025-01-02", promised_on: "2025-01-03", note: null },
    ];
    getReceivableChases.mockResolvedValue({ can_mark: true, marks: [stated({ open_item_id: "r4", history })], customer_delays: [] });
    show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    await within(recv).findByText("Müşteri Dört");
    expect(within(recv).getByText("Geçmiş (2)")).toBeTruthy();
    expect(recv.textContent).toContain("20 Aralık · Arandı · Söz: 27 Aralık · ilk görüşme");
    const order = () => within(recv).getAllByRole("listitem").map((li) => li.textContent ?? "").filter((t) => t.startsWith("Müşteri")).map((t) => (t.startsWith("Müşteri Bir") ? "bir" : "dört"));
    expect(order()).toEqual(["bir", "dört"]);
    fireEvent.click(within(recv).getByText("Sözü geçenler önce"));
    expect(within(recv).getByText("Sözü geçenler önce").getAttribute("aria-pressed")).toBe("true");
    expect(order()).toEqual(["dört", "bir"]);
  });

  it("states a customer's payment history from data, as history, only when the ledger gives it", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    const delays = [{ counterparty: "Müşteri Bir", closed_count: 4, average_delay_days: 12, earliest_delay_days: -2, latest_delay_days: 30 }];
    getReceivableChases.mockResolvedValue({ can_mark: true, marks: [], customer_delays: delays });
    show();
    const recv = await screen.findByRole("region", { name: "Bu hafta tahsil edilecekler" });
    await within(recv).findByText("Müşteri Bir");
    expect(recv.textContent).toContain("Son 4 faturada ortalama vadeden 12 gün sonra ödedi (en erken vadeden 2 gün önce, en geç vadeden 30 gün sonra)");
    expect(recv.textContent).not.toContain("Müşteri İki Son");
    expect(within(recv).getAllByText(/Son 4 faturada/)).toHaveLength(1);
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
    expect(recv.textContent).not.toContain("Arandı:");
    expect((within(recv).getByText("Kaydet") as HTMLButtonElement).disabled).toBe(false);
  });

  it("someone who may not mark sees no buttons; marks that cannot be loaded are said, not hidden", async () => {
    getCashRadar.mockResolvedValue(ageingRadar());
    getMondayBriefing.mockResolvedValue(briefing());
    getReceivableChases.mockResolvedValue({ can_mark: false, marks: [], customer_delays: [] });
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

  it("an old statement and a changed action on one page: no verdict, and the new action is unanswered with the earlier answer as one history line", async () => {
    const stale = { ...openingCashFixture, as_of: "2024-05-04", age_days: 250, stale: true };
    getCashRadar.mockResolvedValue(radar({ opening_cash: stale, starting_cash_as_of: "2024-05-04" }));
    getMondayBriefing.mockResolvedValue(briefing({
      action_type: "collect", action_title: "Tahsilat takibi: Alfa Ltd.", action_detail: "x", answer: null,
      previous_answer: { response: "done", label: "Yaptım", answered_at: "2025-01-03T09:00:00Z", action_title: "Tahsilat takibi: Gama Market", decision_id: "d1" },
    }));
    show();
    const cash = await screen.findByTestId("stale-verdict");
    expect(cash.textContent).toContain("bu veriyle söylenemez");
    const line = await screen.findByTestId("briefing-previous-answer");
    expect(line.textContent).toContain("Önceki öneriye yanıtınız: Yaptım — Gama Market");
    expect(screen.queryByText(/Yanıtınız kayıtlı/)).toBeNull();
    expect(screen.getByText("Yaptım")).toBeTruthy();
  });

  it("next week the same action is asked again with last week's answer as history; 'Gerek yok' stands and can be changed", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(briefing({
      action_type: "collect", action_title: "Tahsilat takibi: Gama Market", action_detail: "x", answer: null,
      week_start: "2025-01-13",
      previous_answer: { response: "deferred", same_action: true, week_start: "2025-01-06", answered_at: "2025-01-07T09:00:00Z", action_title: "Tahsilat takibi: Gama Market" },
    }));
    const first = show();
    expect((await screen.findByTestId("briefing-previous-answer")).textContent).toBe("Geçen hafta yanıtınız: Ertele — 7 Ocak 2025.");
    expect(screen.getByText("Yaptım")).toBeTruthy();
    first.unmount();
    getMondayBriefing.mockResolvedValue(briefing({
      action_type: "collect", action_title: "Tahsilat takibi: Gama Market", action_detail: "x", week_start: "2025-01-13",
      answer: { response: "dismissed", carried: true, week_start: "2025-01-06", answered_at: "2025-01-07T09:00:00Z" },
      previous_answer: null,
    }));
    show();
    expect(await screen.findByText("Yanıtınız kayıtlı: Gerek yok.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Değiştir" })).toBeTruthy();
  });

  it("guard: nothing it renders carries an ISO date, in labels or in the server's own sentences", async () => {
    getCashRadar.mockResolvedValue(radar({
      shortfall: { week: 2, week_start: "2026-12-22", week_end: "2026-12-28", shortfall_cents: 50_000_00, driver: "x", actions: [] },
      runway: {
        status: "computed", level: "warning", basis: "assumed", runway_months: 2.9, attention: true, cash_gone: false, stale: false, upload_path: null,
        message: "DİKKAT: nakit pisti yaklaşık 2,9 ay. Bu bakiye 15 gün önceki ekstreden (30 Kasım 2026); ödeme 2026-12-16 vadeli.",
      },
      not_included: ["Vadesi 2026-12-20 olan bir fatura hesaba katılmadı."],
    }));
    getMondayBriefing.mockResolvedValue(briefing({ sentence_action: "Bu haftanın en kritik yükümlülüğü, 2026-12-16 vadeli ₺64.500,00 tutarındaki ödemedir." }));
    show();
    expect(await screen.findByText(/22–28 Aralık 2026/)).toBeTruthy();
    expect((await screen.findAllByText(/16 Aralık 2026 vadeli/)).length).toBeGreaterThan(0);
    const iso = (document.body.textContent ?? "").match(/.{0,40}\d{4}-\d{2}-\d{2}.{0,20}/g);
    expect(iso).toBeNull();
  });
  it("the reminder drafts and the weekly change both render, once each, in a fixed order", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(briefing());
    getReminderCustomers.mockResolvedValue([{
      customer: "Acme AŞ", open_item_id: "i1", item_count: 1, totals: [{ currency: "TRY", count: 1, amount_cents: 10_000_00 }],
      max_days_overdue: 5, promise: { state: "none", dates: [], suggested: true }, last_prepared: null,
    }]);
    getWeeklyChange.mockResolvedValue({
      ...NO_STORED_PICTURE,
      previous: { available: true, anchor_date: "2026-12-07", recorded_at: "2026-12-07T05:00:00+00:00", days_apart: 7, snapshot_id: "s1" },
      rows: {
        balances: { rows: [{ currency: "TRY", then: { balance_cents: 100_000_00, as_of: "2026-12-06" }, now: { balance_cents: 120_000_00, as_of: "2026-12-13" }, diff_cents: 20_000_00, origin: "world", age_days: 1, stale: false, statements: [], path: "/upload" }] },
        collected: { count: 0, is_empty: true, totals: [], origins: { world: 0, new_data: 0, undetermined: 0 }, records: [], more: 0 },
        payables_paid: { count: 0, is_empty: true, totals: [], origins: { world: 0, new_data: 0, undetermined: 0 }, records: [], more: 0 },
        overdue_receivables: { count: 0, is_empty: true, totals: [], origins: { world: 0, new_data: 0, undetermined: 0 }, records: [], more: 0 },
        overdue_payables: { count: 0, is_empty: true, totals: [], origins: { world: 0, new_data: 0, undetermined: 0 }, records: [], more: 0 },
        entered_window: { count: 0, is_empty: true, totals: [], origins: { world: 0, new_data: 0, undetermined: 0 }, records: [], more: 0 },
        promises: { restricted: true },
        new_data: { is_empty: true, files: { count: 0, records: [], more: 0 }, rows_added: 0, rows_without_file: 0, waiting: { now: 0, new_since: 0, resolved_since: 0, path: "/bekleyen-kayitlar" } },
        decisions: { restricted: true },
      },
    });
    const { container } = show();
    expect(await screen.findByText("Banka bakiyesi (TRY)")).toBeTruthy();
    expect(await screen.findByTestId("reminder-customers")).toBeTruthy();
    expect(screen.getAllByRole("heading", { name: "Tahsilat hatırlatması taslakları" }).length).toBe(1);
    expect(screen.getAllByRole("heading", { name: "Geçen haftadan bu yana ne değişti" }).length).toBe(1);
    const ids = [...container.querySelectorAll("[id]")].map((el) => el.id);
    expect(new Set(ids).size).toBe(ids.length);
    const reminder = screen.getByRole("region", { name: "Tahsilat hatırlatması taslakları" });
    const change = screen.getByRole("region", { name: "Geçen haftadan bu yana ne değişti" });
    // The weekly change comes after the reminders and after the waiting list: first what to do, then what moved.
    expect(reminder.compareDocumentPosition(change) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("when only the weekly change fails, it says so under its own heading and the radar sections do not", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(briefing());
    getWeeklyChange.mockRejectedValue(new Error("boom"));
    show();
    expect(await screen.findByText("Geçen haftayla karşılaştırma yüklenemedi")).toBeTruthy();
    expect(screen.queryAllByText("Bu bölüm yüklenemedi").length).toBe(0);
  });
});

describe("Bu hafta: what the system decided about the bank without an answer", () => {
  const assumed = {
    id: "m1", open_item_id: "i1", counterparty: "ANADOLU UN SANAYİ", document_id: "FA-8841", direction: "payable" as const,
    amount_cents: 14_000_000, currency: "TRY", due_date: "2026-12-29", matched_on: "2026-12-10",
    basis: "counterparty_and_amount", bank_description: "ANADOLU UN SANAYI havale", settles_fully: true, decided_by_person: false,
  };

  it("says which invoice was counted as paid, on what basis, and takes it back with one answer", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(briefing());
    getAssumedSettlements.mockResolvedValue([assumed]);
    show();
    const box = await screen.findByTestId("assumed-paid");
    expect(within(box).getByText("Ödenmiş saydığım faturalar")).toBeTruthy();
    expect(within(box).getByText(/ANADOLU UN SANAYİ · ₺140\.000 borç/)).toBeTruthy();
    expect(box.textContent).toContain("Firma adı ve tam tutar tuttu");
    expect(box.textContent).toContain("ANADOLU UN SANAYI havale");
    fireEvent.click(within(box).getByRole("button", { name: "Geri al, ödenmedi say" }));
    await waitFor(() => expect(undoSettlement).toHaveBeenCalledWith("m1"));
  });

  it("keeps an invoice with an unanswered bank match visible, labelled, and points to the answer", async () => {
    getCashRadar.mockResolvedValue(radar({
      bank_matched_line: "Bankada eşleşen ödeme var, onaylayın: 1 faturanın (₺190.000,00 alacak) bir banka hareketiyle eşleşme önerisi bekliyor. Bu tutarlar haftalarda hâlâ sayılıyor; ödeme banka bakiyesinde zaten olabileceği için iki kez sayılmış olabilirler.",
      bank_matched: [{ id: "i2", counterparty: "ÖRNEK MARKET", document_id: "FT-455", direction: "receivable", amount_cents: 19_000_000,
        currency: "TRY", matched_on: "2026-12-10", due_date: "2026-12-21", match_ids: ["m2"] }],
    }));
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    const box = await screen.findByTestId("bank-matched");
    expect(box.textContent).toContain("Bankada eşleşen ödeme var, onaylayın");
    expect(box.textContent).toContain("ÖRNEK MARKET · ₺190.000 alacak");
    expect(box.textContent).toContain("haftalarda hâlâ sayılıyor");
    expect(box.textContent).not.toContain("eklenmedi");
  });

  it("shows nothing when the system assumed nothing", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    await screen.findByText("Açık fatura yok.");
    expect(screen.queryByTestId("settlement-notice")).toBeNull();
  });
});
