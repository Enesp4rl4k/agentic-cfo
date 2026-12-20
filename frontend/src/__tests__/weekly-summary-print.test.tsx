/**
 * "Haftalık özet çıktısı" (/bu-hafta/yazdir): every section on the sheet, the sentence that names the sections left
 * out, a restricted role, missing data, two currencies, a stale statement, the record that it was prepared, and
 * the same numbers as /bu-hafta for the same records. Every API module the sheet's components call is mocked here.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { useSession } from "next-auth/react";
import { noBasis, openingCashFixture, renderWithQuery } from "./dashboard-mocks";

const getCashRadar = vi.fn();
const getMondayBriefing = vi.fn();
const getReceivableChases = vi.fn();
const getWeeklyChange = vi.fn();
const recordPreparedSummary = vi.fn();
const listPreparedSummaries = vi.fn();
const emptyList = vi.fn().mockResolvedValue([]);

vi.mock("@/lib/api/ledger", () => ({
  getAssumedSettlements: vi.fn().mockResolvedValue([]),
  undoSettlement: vi.fn(),
  getCashRadar: (...a: unknown[]) => getCashRadar(...a),
  getPossibleDuplicates: (...a: unknown[]) => emptyList(...a),
  getProposedSettlements: (...a: unknown[]) => emptyList(...a),
}));
vi.mock("@/lib/api/briefing", () => ({
  getMondayBriefing: (...a: unknown[]) => getMondayBriefing(...a),
  respondToMondayBriefing: vi.fn(),
}));
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: (...a: unknown[]) => getReceivableChases(...a),
  markReceivableChased: vi.fn(),
  undoReceivableChase: vi.fn(),
}));
vi.mock("@/lib/api/reminder-drafts", () => ({ getReminderCustomers: vi.fn().mockResolvedValue([]) }));
vi.mock("@/lib/api/cek-senet", () => ({ getCekSenet: vi.fn().mockResolvedValue({ today: "2025-01-10", can_edit: true, items: [], totals: [] }) }));
vi.mock("@/lib/api/heldAnalyses", () => ({ listHeldAnalyses: (...a: unknown[]) => emptyList(...a) }));
vi.mock("@/lib/api/heldRows", () => ({ listHeldRows: (...a: unknown[]) => emptyList(...a) }));
vi.mock("@/lib/api/planChanges", () => ({ listPlanChanges: vi.fn().mockResolvedValue({ changes: [] }) }));
vi.mock("@/lib/api/agentReview", () => ({ getReviewQueue: (...a: unknown[]) => emptyList(...a) }));
vi.mock("@/lib/api/accountQuestions", () => ({ listAccountQuestions: vi.fn().mockResolvedValue({ questions: [] }) }));
vi.mock("@/lib/api/weekly-change", () => ({ getWeeklyChange: (...a: unknown[]) => getWeeklyChange(...a) }));
vi.mock("@/lib/api/weekly-summary", () => ({
  recordPreparedSummary: (...a: unknown[]) => recordPreparedSummary(...a),
  listPreparedSummaries: (...a: unknown[]) => listPreparedSummaries(...a),
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import BuHaftaPage from "@/app/(dashboard)/bu-hafta/page";
import WeeklySummaryPrintPage from "@/app/(dashboard)/bu-hafta/yazdir/page";

const week = (n: number, over: Record<string, unknown> = {}) => ({
  week: n, start_date: "2025-01-06", end_date: "2025-01-12", inflow_cents: 0, outflow_cents: 0, net_cents: 0, end_balance_cents: 0,
  receivables: [], payables: [], inflow_basis: noBasis, outflow_basis: noBasis, ...over,
});
const item = (id: string, who: string, over: Record<string, unknown> = {}) => ({
  id, counterparty: who, description: null, amount_cents: 2_500_00, due_date: "2025-01-11", expected_date: "2025-01-11", delay_days: 0,
  is_overdue: false, instrument: "invoice", rescheduled: false, basis: "known", basis_reason: "document_due_date", basis_inputs: {}, ...over,
});
const late = (id: string, who: string, due: string, cents: number) => item(id, who, { amount_cents: cents, due_date: due, expected_date: due, is_overdue: true });
const radar = (over: Record<string, unknown> = {}) => ({
  anchor_date: "2025-01-10", currency: "TRY", starting_cash_cents: 100_000_00, starting_cash_as_of: "2025-01-09", opening_cash: openingCashFixture,
  weeks: [week(1), week(2)], shortfall: null, overdue_receivables: [], overdue_payables_cents: 0, undated_receivables_cents: 0,
  undated_payables_cents: 0, beyond_horizon_cents: 0, other_currency_items: 0, other_currency_totals: [], other_currency_balances: [],
  unproven_statements: [], not_included: [], runway: null, awaiting_decision: null, ...over,
});
const rich = () => radar({
  weeks: [
    week(1, { payables: [item("p1", "Tedarikçi A"), item("p2", "Vergi Dairesi", { instrument: "tax", amount_cents: 18_000_00 })], receivables: [item("c1", "Müşteri Yeni", { amount_cents: 7_500_00 })] }),
    week(2, { payables: [item("p3", "Çek Bankası", { instrument: "cheque", amount_cents: 12_000_00, expected_date: "2025-01-15" }), item("p4", "Tedarikçi B", { expected_date: "2025-01-16" })] }),
  ],
  overdue_receivables: [late("o1", "Müşteri Bir", "2025-01-05", 1_000_00), late("o2", "Müşteri İki", "2024-12-01", 2_000_00)],
  undated_receivables_cents: 750_00,
  other_currency_items: 1,
  other_currency_totals: [{ currency: "USD", count: 1, receivable_cents: 1_000_00, payable_cents: 0, recurring_payable_cents: 0, tax_payable_cents: 0 }],
  other_currency_balances: [{ currency: "USD", balance_cents: 3_200_00, as_of: "2024-12-01", accounts: 1 }],
  awaiting_decision: { rows: { count: 2, path: "/bekleyen-kayitlar", text: "2 satır cevabınızı bekliyor." }, documents: null },
});
const briefing = (over: Record<string, unknown> = {}) => ({
  state: "computed", action_type: "none", action_title: "", action_detail: "", sentence_action: "", upload_path: null, ledger_update: null,
  week_start: "2025-01-06", fingerprint: "f", promises: null, ...over,
});
const group = (items: unknown[] = []) => ({ items, totals: items.length ? [{ currency: "TRY", count: items.length, amount_cents: 4_000_00 }] : [] });
const promise = (id: string, who: string) => ({
  open_item_id: id, counterparty: who, amount_cents: 4_000_00, currency: "TRY", promised_on: "2025-01-09", recorded_on: "2025-01-02", recorded_by: null,
  moved: 0, matched_on: null, days_since_promise: 1, path: "/x",
});
const withPromises = () => briefing({
  promises: { week_start: "2025-01-06", week_end: "2025-01-12", previous_week_start: "2024-12-30", this_week: group([promise("s1", "Söz Müşteri")]), broken: group(), kept: group(), is_empty: false },
});
const stored = { week_start: "2025-01-06", as_of: "2025-01-10", previous: { available: false, sentence: "x" }, rows: null };
const setRole = (role: string) => vi.mocked(useSession).mockReturnValue({ data: { user: { id: "1", email: "ayse@example.com", name: "Ayşe Yılmaz", role, orgId: "org1" }, accessToken: "t" }, status: "authenticated" } as never);
const sheet = () => screen.getByRole("main");
const region = (name: string) => within(sheet()).getByRole("region", { name });
const showPrint = () => renderWithQuery(<WeeklySummaryPrintPage />);
const SECTION_NAMES = ["Nakit durumu", "Bu hafta ödenecekler", "Bu hafta tahsil edilecekler", "Vadesi geçmiş alacaklar", "Söz verilen tahsilatlar", "Önümüzdeki 14 gün yükümlülükleri", "Geçen haftadan bu yana ne değişti"];

beforeEach(() => {
  for (const f of [getCashRadar, getMondayBriefing, getWeeklyChange, recordPreparedSummary, listPreparedSummaries]) f.mockReset();
  getReceivableChases.mockReset().mockResolvedValue({ can_mark: true, marks: [], customer_delays: [] });
  getCashRadar.mockResolvedValue(rich());
  getMondayBriefing.mockResolvedValue(withPromises());
  getWeeklyChange.mockResolvedValue(stored);
  listPreparedSummaries.mockResolvedValue({ can_read: true, rows: [] });
  recordPreparedSummary.mockResolvedValue({ id: "d1", prepared_at: "2025-01-10T09:30:00+00:00", included: [], hidden: [] });
  window.print = vi.fn();
  setRole("admin");
});
afterEach(cleanup);

describe("Haftalık özet çıktısı", () => {
  it("puts every section, the header and the always-printed block on the sheet", async () => {
    showPrint();
    for (const name of SECTION_NAMES) expect(await within(sheet()).findByRole("region", { name })).toBeTruthy();
    expect(within(sheet()).getByRole("heading", { name: "Haftalık nakit özeti" })).toBeTruthy();
    const header = sheet().querySelector("header")?.textContent ?? "";
    expect(header).toContain("Test Org");
    expect(header).toContain("6–12 Ocak 2025");
    expect(header).toContain("Ayşe Yılmaz");
    expect(header).toContain("Hazırlanma zamanı");
    expect(region("Önümüzdeki 14 gün yükümlülükleri").textContent).toMatch(/Vergi takvimi[\s\S]*Vergi Dairesi[\s\S]*Çek ve senetler[\s\S]*Çek Bankası[\s\S]*İkinci haftanın faturaları[\s\S]*Tedarikçi B/);
    expect(region("Vadesi geçmiş alacaklar").textContent).toContain("Müşteri Bir");
    expect(region("Bu hafta tahsil edilecekler").textContent).toContain("Müşteri Yeni");
    expect(region("Söz verilen tahsilatlar").textContent).toContain("Söz Müşteri");
    expect(region("Bu özette olmayanlar ve bilinmeyenler").textContent).toContain("2 satır cevabınızı bekliyor.");
    expect(region("Hesaba katılmayanlar")).toBeTruthy();
    expect(screen.queryByTestId("hidden-notice")).toBeNull();
    expect(screen.getByTestId("print-footer").textContent).toContain("Tiphys bu özeti kayıtlardan üretir; kayıtlarda olmayan bir şeyi içermez.");
  });

  it("prints a customer's name as text, not as a link to the customer card, while /bu-hafta links it", async () => {
    const { unmount } = renderWithQuery(<BuHaftaPage />);
    const onPage = await within(document.body).findByText("Müşteri Bir");
    expect(onPage.closest("a")?.getAttribute("href")).toBe("/musteriler/o1");
    unmount();
    showPrint();
    const onSheet = await within(sheet()).findByText("Müşteri Bir");
    expect(onSheet.closest("a")).toBeNull();
    expect(sheet().querySelector('a[href^="/musteriler"]')).toBeNull();
  });

  it("names the sections left out on the paper and in every page footer", async () => {
    showPrint();
    await within(sheet()).findByRole("region", { name: "Nakit durumu" });
    fireEvent.click(screen.getByRole("checkbox", { name: "Vadesi geçmiş alacaklar" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Nakit durumu" }));
    expect(screen.getByTestId("hidden-notice").textContent).toBe("Bu çıktıda şu bölümler gizlendi: Nakit durumu, Vadesi geçmiş alacaklar.");
    expect(within(sheet()).queryByRole("region", { name: "Vadesi geçmiş alacaklar" })).toBeNull();
    expect(within(sheet()).queryByRole("region", { name: "Nakit durumu" })).toBeNull();
    expect(screen.getByTestId("print-footer").textContent).toContain("Kısmi özet: bazı bölümler gizlendi");
    expect(region("Bu özette olmayanlar ve bilinmeyenler")).toBeTruthy(); // the block that cannot be unticked
  });

  it("lists what a read-only member is not given and records nothing when they print", async () => {
    setRole("viewer");
    showPrint();
    await within(sheet()).findByRole("region", { name: "Nakit durumu" });
    expect(screen.getByTestId("restricted-notice").textContent).toBe("Yetkiniz olmadığı için bu çıktıda yok: Söz verilen tahsilatlar, Geçen haftadan bu yana, Karar bekleyenler.");
    expect(screen.getByRole("checkbox", { name: /Söz verilen tahsilatlar/ })).toBeDisabled();
    expect(within(sheet()).queryByRole("region", { name: "Söz verilen tahsilatlar" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Yazdır / PDF olarak kaydet" }));
    await waitFor(() => expect(window.print).toHaveBeenCalled());
    expect(recordPreparedSummary).not.toHaveBeenCalled();
    expect(listPreparedSummaries).not.toHaveBeenCalled();
    expect(screen.getByTestId("record-note").textContent).toContain("kayda geçirilmedi");
  });

  it("says missing data is missing: no balance, no week, failing sections", async () => {
    getCashRadar.mockRejectedValue(new Error("boom"));
    showPrint();
    await waitFor(() => expect(within(sheet()).getAllByText("Bu bölüm yüklenemedi").length).toBeGreaterThan(2));
    expect(sheet().querySelector("header")?.textContent).toContain("Kayıtlardan okunamadı");
    getCashRadar.mockReset().mockResolvedValue(radar({ starting_cash_cents: null, starting_cash_as_of: null, opening_cash: null, unproven_statements: [{ filename: "a.csv", reason: "Bakiye zinciri tutmuyor" }] }));
    cleanup();
    showPrint();
    expect(await within(sheet()).findByText("Banka bakiyesi bilinmiyor")).toBeTruthy();
    expect(within(sheet()).getByText(/Bakiye zinciri tutmuyor/)).toBeTruthy();
  });

  it("keeps two currencies on their own lines with their statement dates and ages, and never adds them", async () => {
    showPrint();
    const other = await within(sheet()).findByRole("region", { name: "Hesaba katılmayanlar" });
    const usd = within(other).getByText(/3\.200/).closest("li");
    expect(usd?.textContent).toContain("1 Aralık");
    expect(usd?.textContent).toContain("40 gün önce");
    expect(usd?.textContent).toContain("eski ekstre");
    expect(usd?.textContent).not.toContain("₺");
    expect(region("Nakit durumu").textContent).toContain("100.000");
  });

  it("flags a stale statement with its age in the cash block and in the unknowns", async () => {
    const stale = { ...openingCashFixture, stale: true, age_days: 21, as_of: "2024-12-20", accounts: [{ name: "Ana hesap", as_of: "2024-12-20", balance_cents: 100_000_00, basis: "known", behind_days: 0, currency: "TRY", currency_assumed: false, gaps: [], identity_uncertain: false, lagging: false, statements: 1 }] };
    getCashRadar.mockResolvedValue(radar({ opening_cash: stale }));
    showPrint();
    expect((await within(sheet()).findByRole("region", { name: "Nakit durumu" })).textContent).toContain("21");
    expect(region("Bu özette olmayanlar ve bilinmeyenler").textContent).toContain("Ana hesap: son ekstre 20 Aralık 2024, 21 gün önce");
  });

  it("says on the paper when the ledger is still being updated", async () => {
    getCashRadar.mockResolvedValue(radar({ ledger_update: "guncelleniyor" }));
    showPrint();
    expect((await within(sheet()).findByRole("region", { name: "Bu özette olmayanlar ve bilinmeyenler" })).textContent).toContain("Defter şu anda güncelleniyor");
  });

  it("records who, when and which sections when it is printed, shows the server's time, then opens the print window", async () => {
    showPrint();
    await within(sheet()).findByRole("region", { name: "Nakit durumu" });
    fireEvent.click(screen.getByRole("checkbox", { name: "Geçen haftadan bu yana" }));
    fireEvent.click(screen.getByRole("button", { name: "Yazdır / PDF olarak kaydet" }));
    await waitFor(() => expect(window.print).toHaveBeenCalled());
    expect(recordPreparedSummary).toHaveBeenCalledWith(
      ["cash", "payables", "receivables", "overdue", "promises", "obligations", "waiting"],
      ["change"],
      false,
    );
    expect(sheet().querySelector("header")?.textContent).toContain("10 Ocak 2025 12:30"); // 09:30 UTC, Istanbul
    expect(screen.getByTestId("record-note").textContent).toBe("Hazırlandığı kayda geçirildi.");
  });

  it("prints anyway when the record cannot be written, and the paper says so", async () => {
    recordPreparedSummary.mockRejectedValue(new Error("down"));
    showPrint();
    await within(sheet()).findByRole("region", { name: "Nakit durumu" });
    fireEvent.click(screen.getByRole("button", { name: "Yazdır / PDF olarak kaydet" }));
    await waitFor(() => expect(window.print).toHaveBeenCalled());
    expect(screen.getByTestId("record-note").textContent).toContain("kayda geçirilemedi");
  });

  it("shows 'Hazırlanan özetler' with who, when and what was left out; never 'gönderildi'", async () => {
    listPreparedSummaries.mockResolvedValue({ can_read: true, rows: [
      { id: "d1", prepared_at: "2025-01-10T09:30:00+00:00", prepared_by: "Ayşe Yılmaz", included: ["cash"], hidden: ["overdue"] },
      { id: "d2", prepared_at: "2025-01-03T07:00:00+00:00", prepared_by: null, included: [], hidden: [] },
    ] });
    showPrint();
    const list = await screen.findByRole("region", { name: "Hazırlanan özetler" });
    await within(list).findByText(/Ayşe Yılmaz/);
    expect(list.textContent).toContain("Gizlenen: Vadesi geçmiş alacaklar");
    expect(list.textContent).toContain("Tüm bölümler vardı");
    expect(list.textContent).toContain("Bilinmiyor");
    expect(list.textContent).not.toMatch(/gönderil|paylaşıl/i);
  });

  it("shows the same numbers as /bu-hafta for the same records", async () => {
    const numbers = (el: HTMLElement) => (el.textContent ?? "").match(/\d[\d.,]*\d/g) ?? [];
    const names = SECTION_NAMES.filter((n) => !["Vadesi geçmiş alacaklar", "Bu hafta tahsil edilecekler", "Önümüzdeki 14 gün yükümlülükleri"].includes(n));
    const { unmount } = renderWithQuery(<BuHaftaPage />);
    await within(document.body).findByText("Söz Müşteri");
    await within(document.body).findByText("Müşteri Bir");
    const onPage = Object.fromEntries(names.map((n) => [n, numbers(screen.getByRole("region", { name: n }))]));
    const hesap = numbers(screen.getByRole("region", { name: "Hesaba katılmayanlar" }));
    const pageList = numbers(screen.getByRole("region", { name: "Bu hafta tahsil edilecekler" }));
    unmount();
    showPrint();
    await within(sheet()).findByText("Söz Müşteri");
    for (const n of names) expect(numbers(region(n)), n).toEqual(onPage[n]);
    expect(numbers(region("Hesaba katılmayanlar"))).toEqual(hesap);
    // the overdue half of the page's receivables is the sheet's own section; the two halves are the page's list
    const sheetOverdue = numbers(region("Vadesi geçmiş alacaklar"));
    const sheetWeek = numbers(region("Bu hafta tahsil edilecekler"));
    expect([...sheetOverdue, ...sheetWeek].sort()).toEqual([...pageList].sort());
  });
});

const fold = (text: string) => text.replace(/[İIı]/g, "i").toLowerCase().replace(/ş/g, "s").replace(/ğ/g, "g").replace(/ü/g, "u").replace(/ö/g, "o").replace(/ç/g, "c");
const ORIGINALS = ["yildiz", "tekstil", "isik gida", "omer", "celik", "kozmetik", "soz musteri"];
const named = () => radar({
  weeks: [
    week(1, {
      payables: [item("p1", "İSTANBUL YILDIZ TEKSTİL A.Ş.", { description: "ISTANBUL YILDIZ TEKSTIL fatura 12/2025 (Yıldız Tekstil'e ödeme)" })],
      receivables: [item("c1", "Işık Gıda Ltd.", { amount_cents: 7_500_00, description: "ışık gıda ltd. satış faturası" })],
    }),
    week(2, { payables: [item("p2", "Öz Kozmetik Ltd.", { expected_date: "2025-01-16", description: "Kozmetik alımı" })] }),
  ],
  overdue_receivables: [late("o1", "Ömer Çelik", "2025-01-05", 1_000_00), late("o2", "IŞIK GIDA LTD.", "2024-12-01", 2_000_00)],
  shortfall: {
    week: 2, week_start: "2025-01-13", week_end: "2025-01-19", shortfall_cents: 50_000_00,
    driver: "2. haftada bakiye eksiye düşüyor; o haftanın en büyük çıkışı: İstanbul Yıldız Tekstil A.Ş. (₺2.500,00).",
    actions: [{ type: "defer_payment", title: "Ödemeyi konuş: İstanbul Yıldız Tekstil A.Ş.", detail: "vade uzatımı için tedarikçiyle görüşülebilir.", amount_cents: 2_500_00 }],
  },
});

describe("Müşteri ve tedarikçi adlarını gizle", () => {
  beforeEach(() => {
    getCashRadar.mockResolvedValue(named());
    getMondayBriefing.mockResolvedValue(briefing({
      promises: { week_start: "2025-01-06", week_end: "2025-01-12", previous_week_start: "2024-12-30", this_week: group([promise("s1", "Işık Gıda Ltd.")]), broken: group(), kept: group(), is_empty: false },
    }));
  });

  const hideNames = async () => {
    showPrint();
    await within(sheet()).findByText(/Ömer Çelik/);
    fireEvent.click(screen.getByRole("checkbox", { name: "Müşteri ve tedarikçi adlarını gizle" }));
  };

  it("shows the names as they are until the owner asks for them to be hidden", async () => {
    showPrint();
    await within(sheet()).findByText(/Ömer Çelik/);
    expect(fold(sheet().textContent ?? "")).toContain("istanbul yildiz tekstil");
    expect(screen.queryByTestId("names-hidden-notice")).toBeNull();
  });

  it("leaves no original name anywhere on the sheet, in text or in labels, whatever the casing", async () => {
    await hideNames();
    await waitFor(() => expect(sheet().textContent).toContain("Tedarikçi 1"));
    const html = fold(sheet().innerHTML);
    for (const name of ORIGINALS) expect(html, name).not.toContain(name);
  });

  it("gives one party one placeholder in every section, and tells the paper the names are hidden", async () => {
    await hideNames();
    await waitFor(() => expect(sheet().textContent).toContain("Tedarikçi 1"));
    const promised = region("Söz verilen tahsilatlar").textContent ?? "";
    const overdue = region("Vadesi geçmiş alacaklar").textContent ?? "";
    const weekReceivables = region("Bu hafta tahsil edilecekler").textContent ?? "";
    expect(promised).toContain("Müşteri 1"); // Işık Gıda, written three ways across the sheet
    expect(overdue).toContain("Müşteri 1");
    expect(overdue).toContain("Müşteri 2");
    expect(weekReceivables).toContain("Müşteri 1");
    expect(region("Bu hafta ödenecekler").textContent).toContain("Tedarikçi 1");
    expect(region("Nakit durumu").textContent).toContain("Tedarikçi 1");
    expect(screen.getByTestId("names-hidden-notice").textContent).toBe("Bu çıktıda müşteri ve tedarikçi adları gizlendi.");
    expect(screen.getByTestId("print-footer").textContent).toContain("Kısmi özet: müşteri ve tedarikçi adları gizlendi");
    expect(screen.getByTestId("footer-preview").textContent).toContain("Kısmi özet");
    expect(screen.queryByTestId("hidden-notice")).toBeNull(); // no section was left out
  });

  it("says both things in the footer when sections are left out as well, and records that names were hidden", async () => {
    await hideNames();
    fireEvent.click(screen.getByRole("checkbox", { name: "Geçen haftadan bu yana" }));
    expect(screen.getByTestId("print-footer").textContent).toContain("Kısmi özet: bazı bölümler ile müşteri ve tedarikçi adları gizlendi");
    expect(screen.getByTestId("hidden-notice")).toBeTruthy();
    expect(screen.getByTestId("names-hidden-notice")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Yazdır / PDF olarak kaydet" }));
    await waitFor(() => expect(window.print).toHaveBeenCalled());
    expect(recordPreparedSummary).toHaveBeenCalledWith(["cash", "payables", "receivables", "overdue", "promises", "obligations", "waiting"], ["change"], true);
  });

  it("brings the names back when the option is turned off", async () => {
    await hideNames();
    await waitFor(() => expect(sheet().textContent).toContain("Tedarikçi 1"));
    fireEvent.click(screen.getByRole("checkbox", { name: "Müşteri ve tedarikçi adlarını gizle" }));
    await waitFor(() => expect(fold(sheet().textContent ?? "")).toContain("istanbul yildiz tekstil"));
    expect(screen.queryByTestId("names-hidden-notice")).toBeNull();
  });

  it("lists in 'Hazırlanan özetler' that names were hidden", async () => {
    listPreparedSummaries.mockResolvedValue({ can_read: true, rows: [
      { id: "d1", prepared_at: "2025-01-10T09:30:00+00:00", prepared_by: "Ayşe Yılmaz", included: ["cash"], hidden: [], names_hidden: true },
    ] });
    showPrint();
    const list = await screen.findByRole("region", { name: "Hazırlanan özetler" });
    await within(list).findByText(/Müşteri ve tedarikçi adları gizlendi/);
  });

  describe("an old freshest statement: no verdict anywhere", () => {
    const account = (name: string, as_of: string, over: Record<string, unknown> = {}) => ({
      name, as_of, balance_cents: 100_000_00, basis: "known", behind_days: 0, currency: "TRY", currency_assumed: false, gaps: [],
      identity_uncertain: false, lagging: false, statements: 1, ...over,
    });
    const oldRadar = (over: Record<string, unknown> = {}) => radar({
      anchor_date: "2025-01-10", starting_cash_cents: 100_000_00,
      opening_cash: { ...openingCashFixture, stale: true, age_days: 273, as_of: "2024-04-12", accounts: [account("Garanti", "2024-04-12")] },
      weeks: [week(1, { end_balance_cents: 100_000_00 }), week(2, { end_balance_cents: 100_000_00 })], ...over,
    });
    const STALE_SENTENCE = "Son ekstre 12 Nisan 2024 — 273 gün önce. Bu haftanın nakit durumu bu veriyle söylenemez.";
    const noVerdict = (text: string) => {
      expect(text).toContain(STALE_SENTENCE);
      expect(text).not.toMatch(/eksiye düşmüyor|eksiye düşüyor|Nakit açığı/);
    };

    it("/bu-hafta replaces the cash verdict with the missing-data state and an upload link", async () => {
      getCashRadar.mockResolvedValue(oldRadar());
      renderWithQuery(<BuHaftaPage />);
      const section = await screen.findByTestId("stale-verdict");
      noVerdict(section.closest("section")?.textContent ?? "");
      expect(within(section).getByRole("link", { name: "Güncel ekstre yükle" }).getAttribute("href")).toBe("/baglan");
      expect(screen.getByText("Son bilinen bakiye")).toBeTruthy();
      expect(screen.queryByText("Başlangıç nakdi")).toBeNull();
    });

    it("/bu-hafta/yazdir prints the same state, not a verdict", async () => {
      getCashRadar.mockResolvedValue(oldRadar({ shortfall: { week: 2, week_start: "2025-01-13", week_end: "2025-01-19", shortfall_cents: 5_000_00, driver: "x", actions: [] } }));
      showPrint();
      const cash = await within(sheet()).findByRole("region", { name: "Nakit durumu" });
      await within(cash).findByTestId("stale-verdict");
      noVerdict(cash.textContent ?? "");
    });

    it("a current balance still gets its verdict sections (no stale state)", async () => {
      getCashRadar.mockResolvedValue(radar({ opening_cash: { ...openingCashFixture, accounts: [account("Ana", "2025-01-09")] } }));
      showPrint();
      const cash = await within(sheet()).findByRole("region", { name: "Nakit durumu" });
      expect(within(cash).queryByTestId("stale-verdict")).toBeNull();
      expect(cash.textContent).toContain("13 hafta içinde eksiye inmiyor; kira, maaş ve vergi gibi ödemeler girilmedi, bu yüzden bu bir güvence değil.");
    });

    it("lists a stale second account apart, with its date, age and balance, and says it was not added", async () => {
      const opening = {
        ...openingCashFixture, balance_cents: 528_578_00, as_of: "2025-01-09",
        accounts: [account("Garanti", "2025-01-09", { balance_cents: 528_578_00 })],
        left_out: [{ name: "banka_akbank_csv.csv", job_id: "j2", as_of: "2024-03-24", balance_cents: 5_975_960_13, currency: "TRY", behind_days: 292, age_days: 292 }],
      };
      getCashRadar.mockResolvedValue(radar({ starting_cash_cents: 528_578_00, opening_cash: opening }));
      showPrint();
      const cash = await within(sheet()).findByRole("region", { name: "Nakit durumu" });
      const line = await within(cash).findByTestId("left-out-accounts");
      expect(line.textContent).toContain("banka_akbank_csv.csv: son ekstre 24 Mart 2024 (292 gün önce), bakiyesi");
      expect(line.textContent).toContain("5.975.960");
      expect(line.textContent).toContain("güncel olmadığı için kasaya eklenmedi. Güncel ekstre yükle");
      expect(within(line).getByRole("link", { name: "Güncel ekstre yükle" }).getAttribute("href")).toBe("/baglan");
      expect(cash.textContent).toContain("1 hesap, 9 Ocak ekstresi");
      expect(cash.textContent).not.toContain("6.504.538");
    });
  });
});
