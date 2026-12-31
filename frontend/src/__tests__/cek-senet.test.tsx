/**
 * /cek-senet: groups by due day, status words from data only, totals per currency, the cash link as two facts,
 * the empty and error states, the entry form that guesses nothing, and words the page must never use.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getCekSenet = vi.fn();
const addCekSenet = vi.fn();
const cancelCekSenet = vi.fn();
const getCashRadar = vi.fn();

vi.mock("@/lib/api/cek-senet", () => ({
  getCekSenet: (...a: unknown[]) => getCekSenet(...a),
  addCekSenet: (...a: unknown[]) => addCekSenet(...a),
  cancelCekSenet: (...a: unknown[]) => cancelCekSenet(...a),
}));
vi.mock("@/lib/api/ledger", () => ({ getCashRadar: (...a: unknown[]) => getCashRadar(...a) }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test", locale: "tr-TR", base_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, hasTrPack: true, focusMode: false, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
let sessionRole = "owner";
vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { user: { role: sessionRole } }, status: "authenticated" }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import { CekSenetLine } from "@/components/bu-hafta/CekSenetLine";
import CekSenetPage from "@/app/(dashboard)/cek-senet/page";
import { groupItems, notInRadar, parseAmountToCents, weekFacts } from "@/lib/cek-senet";
import type { CekItem } from "@/lib/api/cek-senet";
import { clientError, noBasis, openingCashFixture } from "./dashboard-mocks";
import { tr } from "@/lib/i18n/messages/tr";

const item = (over: Partial<CekItem> = {}): CekItem => ({
  id: "i1", instrument: "cheque", direction: "payable", counterparty: "Tedarikçi AS", description: null, amount_cents: 150_000_00,
  currency: "TRY", due_date: "2025-01-13", status: "not_due", group: "this_week", matched_on: null, has_proposed_match: false,
  owner_stated: true, cancellable: true, ...over,
});
const listing = (items: CekItem[], over: Record<string, unknown> = {}) => ({
  today: "2025-01-10", can_edit: true, items, totals: [], ...over,
});
const week = (n: number, start: string, end: string, over: Record<string, unknown> = {}) => ({
  week: n, start_date: start, end_date: end, inflow_cents: 0, outflow_cents: 0, net_cents: 0, end_balance_cents: 0,
  receivables: [], payables: [], inflow_basis: noBasis, outflow_basis: noBasis,
  cheque_inflow_cents: 0, cheque_outflow_cents: 0, end_balance_without_cheques_cents: 0, ...over,
});
const radar = (over: Record<string, unknown> = {}) => ({
  anchor_date: "2025-01-10", currency: "TRY", starting_cash_cents: 100_000_00, starting_cash_as_of: "2025-01-09", opening_cash: openingCashFixture,
  weeks: [week(1, "2025-01-10", "2025-01-16")], shortfall: null, overdue_receivables: [], overdue_payables_cents: 0,
  undated_receivables_cents: 0, undated_payables_cents: 0, beyond_horizon_cents: 0, other_currency_items: 0, other_currency_totals: [],
  other_currency_balances: [], unproven_statements: [], not_included: [], runway: null, ...over,
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><CekSenetPage /></QueryClientProvider>);
}

beforeEach(() => {
  sessionRole = "owner";
  getCekSenet.mockReset();
  addCekSenet.mockReset();
  cancelCekSenet.mockReset();
  getCashRadar.mockReset().mockResolvedValue(radar());
});

describe("lib/cek-senet", () => {
  it("reads Turkish amounts and guesses nothing else", () => {
    expect(parseAmountToCents("12.500,75")).toBe(1_250_075);
    expect(parseAmountToCents("1250")).toBe(125_000);
    expect(parseAmountToCents("1.250")).toBe(125_000);
    expect(parseAmountToCents("10,5")).toBe(1_050);
    for (const bad of ["12500.75", "1,2,3", "", "abc", "0", "0,00", "12.50", "-5"]) expect(parseAmountToCents(bad)).toBeNull();
  });

  it("groups in the fixed order and leaves empty groups out", () => {
    const groups = groupItems([item({ id: "a", group: "later" }), item({ id: "b", group: "overdue" }), item({ id: "c", group: "later" })]);
    expect(groups.map((g) => [g.group, g.items.map((i) => i.id)])).toEqual([["overdue", ["b"]], ["later", ["a", "c"]]]);
  });

  it("puts what falls due in a week beside the radar's own balance, in the radar's currency only", () => {
    const r = radar({ weeks: [week(1, "2025-01-10", "2025-01-16", { end_balance_cents: 10_000_00 }), week(2, "2025-01-17", "2025-01-23", { end_balance_cents: 900_000_00 })] });
    const facts = weekFacts([
      item({ id: "a", amount_cents: 50_000_00, due_date: "2025-01-12" }),
      item({ id: "b", amount_cents: 7_000_00, due_date: "2025-01-18" }),
      item({ id: "usd", amount_cents: 999_00, currency: "USD", due_date: "2025-01-12" }),
      item({ id: "rec", direction: "receivable", amount_cents: 1_00, due_date: "2025-01-12" }),
      item({ id: "done", amount_cents: 1_00, due_date: "2025-01-12", status: "matched" }),
    ], r);
    expect(facts.map((f) => [f.week, f.dueCents, f.balanceCents, f.negative])).toEqual([[1, 50_000_00, 10_000_00, false], [2, 7_000_00, 900_000_00, false]]);
    expect(weekFacts([item({ due_date: "2025-01-12" })], radar({ weeks: [week(1, "2025-01-10", "2025-01-16", { end_balance_cents: -1_00 })] }))[0].negative).toBe(true);
    expect(weekFacts([item({ due_date: "2025-01-12" })], radar({ starting_cash_cents: null }))[0].balanceCents).toBeNull();
  });

  it("prints no balance beside what falls due when the statement is old (the radar's one verdict rule)", () => {
    const r = radar({ weeks: [week(1, "2025-01-10", "2025-01-16", { end_balance_cents: -5_00 })], opening_cash: { stale: true } as never });
    const [fact] = weekFacts([item({ due_date: "2025-01-12" })], r);
    expect(fact.balanceCents).toBeNull();
    expect(fact.negative).toBe(false);
  });

  it("says why the radar does not hold an open item", () => {
    const r = radar({ weeks: [week(1, "2025-01-10", "2025-01-16", { payables: [{ id: "a" }] })] });
    const items = [item({ id: "a" }), item({ id: "z" }), item({ id: "m", status: "matched" }), item({ id: "u", currency: "USD" }), item({ id: "n", due_date: null })];
    expect(notInRadar(items, r)).toEqual({ otherCurrency: 1, noDate: 1, other: 1 });
  });
});

describe("Çek ve senetler page", () => {
  it("lists what we pay and what we collect apart, grouped, with status words from data", async () => {
    getCekSenet.mockResolvedValue(listing([
      item({ id: "p1", group: "overdue", status: "overdue_unmatched", due_date: "2025-01-02", counterparty: "Geçmiş Ltd", has_proposed_match: true }),
      item({ id: "p2", group: "this_week", status: "due_today", due_date: "2025-01-10", counterparty: "Bugün AS" }),
      item({ id: "p3", group: "next_30_days", status: "not_due", due_date: "2025-01-25", counterparty: "Yakın AS" }),
      item({ id: "r1", direction: "receivable", instrument: "promissory_note", group: "matched", status: "matched", matched_on: "2025-01-08", counterparty: "Müşteri AS", cancellable: false }),
    ], { totals: [{ direction: "payable", currency: "TRY", count: 3, amount_cents: 450_000_00 }, { direction: "payable", currency: "USD", count: 1, amount_cents: 10_00 }] }));
    show();
    const pay = await screen.findByRole("region", { name: "Verdiğimiz (ödenecek)" });
    const get = screen.getByRole("region", { name: "Aldığımız (tahsil edilecek)" });
    expect(within(pay).getByText("Geçmiş Ltd", { exact: false })).toBeTruthy();
    expect(within(pay).queryByText("Müşteri AS", { exact: false })).toBeNull();
    expect(within(pay).getByText(/Vadesi geçti, bankada eşleşen hareket yok/)).toBeTruthy();
    expect(within(pay).getByText("Vadesi geçmiş")).toBeTruthy();
    expect(within(pay).getByText("Gelecek 30 gün")).toBeTruthy();
    expect(within(pay).getByText(/Vadesi bugün/)).toBeTruthy();
    expect(within(pay).getByText(/Vadesi gelmedi/)).toBeTruthy();
    expect(within(pay).getByText("Bankada olası bir eşleşme önerildi; yanıtınızı bekliyor.")).toBeTruthy();
    expect(within(get).getByText("Bankada eşleşti")).toBeTruthy();
    expect(within(get).getByText(/Bankada eşleşti \(8 Ocak 2025\)/)).toBeTruthy();
    expect(within(get).getByText(/Senet/)).toBeTruthy();
    // Totals: one line per currency, never one number for both.
    const totals = within(pay).getAllByText(/adet ·/);
    expect(totals).toHaveLength(2);
    expect(totals[0].textContent).toContain("3 adet");
    expect(totals[1].textContent).toContain("1 adet");
    expect(within(pay).getAllByText("Sizin girdiğiniz").length).toBeGreaterThan(0);
  });

  it("empty: explains what to add; a reader is told who can", async () => {
    getCekSenet.mockResolvedValue(listing([]));
    const first = show();
    expect(await screen.findByText(/Çek\/senet ekle” ile/)).toBeTruthy();
    first.unmount();
    getCekSenet.mockResolvedValue(listing([], { can_edit: false }));
    show();
    expect(await screen.findByText(/Kayıt ekleme yetkisi/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Çek/senet ekle" })).toBeNull();
  });

  it("an amount the owner typed is shown as typed: kuruş kept, whole lira stay whole", async () => {
    getCekSenet.mockResolvedValue(listing([
      item({ id: "k", counterparty: "Kuruşlu Ltd.", amount_cents: 1_250_075 }),
      item({ id: "w", counterparty: "Tam Ltd.", amount_cents: 3_500_000 }),
    ], { totals: [{ direction: "payable", currency: "TRY", count: 2, amount_cents: 4_750_075 }] }));
    show();
    expect((await screen.findByText(/Kuruşlu Ltd\./)).closest("li, div")?.textContent).toContain("₺12.500,75");
    expect(screen.queryByText("₺12.501")).toBeNull();
    expect(document.body.textContent).toContain("₺35.000");
    expect(document.body.textContent).not.toContain("₺35.000,00");
    expect(document.body.textContent).toContain("₺47.500,75");
  });

  it("failing: says so with a retry that works", async () => {
    getCekSenet.mockRejectedValueOnce(new Error("boom")).mockResolvedValue(listing([item()]));
    show();
    expect(await screen.findByText("Bu bölüm yüklenemedi")).toBeTruthy();
    fireEvent.click(screen.getByText("Yeniden dene"));
    expect(await screen.findByText(/Tedarikçi AS/)).toBeTruthy();
  });

  it("cash link: what falls due and the radar's own balance, never compared; only a negative balance is called out", async () => {
    getCekSenet.mockResolvedValue(listing([item({ amount_cents: 50_000_00, due_date: "2025-01-12" })]));
    getCashRadar.mockResolvedValue(radar({ weeks: [week(1, "2025-01-10", "2025-01-16", { end_balance_cents: 10_000_00, payables: [{ id: "i1" }] })] }));
    const first = show();
    const cash = await screen.findByRole("region", { name: "Nakit rotasındaki yeri: önümüzdeki 30 gün" });
    expect(await within(cash).findByText(/Bu hafta vadesi gelen verdiğimiz çek\/senet/)).toBeTruthy();
    expect(within(cash).getByText(/Bunlar ödendikten sonra hafta sonu öngörülen bakiye/).textContent).toContain("(nakit radarından)");
    // 500.000 due against a 100.000 balance: still no comparison sentence, since the balance already has it subtracted.
    expect(within(cash).queryByText(/büyük/)).toBeNull();
    expect(within(cash).queryByText("Hafta sonu öngörülen bakiye eksiye düşüyor.")).toBeNull();
    // A cheque we gave: not deducted from today's balance, an outflow in its due week.
    expect(within(cash).getByText("Verdiğimiz çek/senet bugünkü bakiyeden düşülmedi; vadesinde Nakit rotasında çıkış olarak gösterilir.")).toBeTruthy();
    expect(within(cash).queryByText(/tahsil edilirse/)).toBeNull();
    first.unmount();
    getCashRadar.mockResolvedValue(radar({ weeks: [week(1, "2025-01-10", "2025-01-16", { end_balance_cents: -5_00, payables: [{ id: "i1" }] })] }));
    show();
    expect(await screen.findByText("Hafta sonu öngörülen bakiye eksiye düşüyor.")).toBeTruthy();
  });

  it("a cheque we are to collect: not in today's balance, in the cash route as 'if collected' (prova 10 bulgu 1)", async () => {
    getCekSenet.mockResolvedValue(listing([item({ id: "r1", direction: "receivable", amount_cents: 50_000_00, due_date: "2025-01-15" })]));
    getCashRadar.mockResolvedValue(radar({ weeks: [week(1, "2025-01-10", "2025-01-16", { receivables: [{ id: "r1" }] })] }));
    show();
    const cash = await screen.findByRole("region", { name: "Nakit rotasındaki yeri: önümüzdeki 30 gün" });
    expect(await within(cash).findByText("Bugünkü bakiyeye dahil değil; vadesinde Nakit rotasında 'tahsil edilirse' diye gösterilir.")).toBeTruthy();
    // The old, contradictory sentence for an item the radar DOES hold must not appear.
    expect(within(cash).queryByText(/ufkunun dışında/)).toBeNull();
    expect(within(cash).queryByText(/Verdiğimiz çek\/senet bugünkü bakiyeden/)).toBeNull();
  });

  it("cash link: items the radar does not hold are named by group as not in that balance; unknown balance stays unknown", async () => {
    getCekSenet.mockResolvedValue(listing([
      item({ id: "a", amount_cents: 5_000_00, due_date: "2025-01-12" }),
      item({ id: "usd", currency: "USD", due_date: "2025-01-12" }),
      item({ id: "nd", due_date: null, group: "undated", status: "no_due_date" }),
    ]));
    getCashRadar.mockResolvedValue(radar({ weeks: [week(1, "2025-01-10", "2025-01-16", { end_balance_cents: 90_000_00, payables: [{ id: "a" }] })] }));
    const first = show();
    const cash = await screen.findByRole("region", { name: "Nakit rotasındaki yeri: önümüzdeki 30 gün" });
    expect(await within(cash).findByText("1 kalem başka para biriminde olduğu için bu bakiyeye dahil değil.")).toBeTruthy();
    expect(within(cash).getByText("1 kalemin vade tarihi yok; bu bakiyeye dahil değil.")).toBeTruthy();
    first.unmount();
    getCekSenet.mockResolvedValue(listing([item({ due_date: "2025-01-12" })]));
    getCashRadar.mockResolvedValue(radar({ starting_cash_cents: null }));
    show();
    expect(await screen.findByText(/bilinmiyor \(banka bakiyesi yok\)/)).toBeTruthy();
    expect(screen.queryByText(/eksiye düşüyor/)).toBeNull();
  });

  it("the radar failing does not take the list down", async () => {
    getCekSenet.mockResolvedValue(listing([item()]));
    getCashRadar.mockRejectedValue(new Error("radar"));
    show();
    expect(await screen.findByText(/Tedarikçi AS/)).toBeTruthy();
    await waitFor(() => expect(screen.getByText("Bu bölüm yüklenemedi")).toBeTruthy());
  });

  it("entry form: type, direction and currency start empty; a malformed amount is refused, not guessed", async () => {
    getCekSenet.mockResolvedValue(listing([item()]));
    addCekSenet.mockResolvedValue({ id: "n1" });
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Çek/senet ekle" }));
    const form = screen.getByRole("form", { name: "Çek/senet ekle" });
    for (const name of ["Tür", "Yön", "Para birimi"]) expect((within(form).getByLabelText(name) as HTMLSelectElement).value).toBe("");
    expect(within(form).getByText(/sizin girdiğiniz bilgi olarak saklanır/)).toBeTruthy();
    fireEvent.change(within(form).getByLabelText("Tür"), { target: { value: "cheque" } });
    fireEvent.change(within(form).getByLabelText("Yön"), { target: { value: "receivable" } });
    fireEvent.change(within(form).getByLabelText("Cari"), { target: { value: "Yeni Müşteri" } });
    fireEvent.change(within(form).getByLabelText(/^Tutar/), { target: { value: "12500.75" } });
    fireEvent.change(within(form).getByLabelText("Para birimi"), { target: { value: "TRY" } });
    fireEvent.change(within(form).getByLabelText("Vade"), { target: { value: "2025-02-01" } });
    fireEvent.submit(form);
    expect(await within(form).findByText("Tutarı 12.500,75 biçiminde yazın.")).toBeTruthy();
    expect(addCekSenet).not.toHaveBeenCalled();
    fireEvent.change(within(form).getByLabelText(/^Tutar/), { target: { value: "12.500,75" } });
    fireEvent.submit(form);
    await waitFor(() => expect(addCekSenet).toHaveBeenCalledTimes(1));
    expect(addCekSenet.mock.calls[0][0]).toMatchObject({
      instrument: "cheque", direction: "receivable", counterparty: "Yeni Müşteri", amount_cents: 1_250_075, currency: "TRY", due_date: "2025-02-01",
    });
  });

  it("adding a cheque makes the page ask the cash radar again, so both screens tell one story (prova 10 bulgu 1)", async () => {
    getCekSenet.mockResolvedValue(listing([item()]));
    addCekSenet.mockResolvedValue({ id: "n1" });
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Çek/senet ekle" }));
    await waitFor(() => expect(getCashRadar).toHaveBeenCalledTimes(1));
    const form = screen.getByRole("form", { name: "Çek/senet ekle" });
    fireEvent.change(within(form).getByLabelText("Tür"), { target: { value: "cheque" } });
    fireEvent.change(within(form).getByLabelText("Yön"), { target: { value: "receivable" } });
    fireEvent.change(within(form).getByLabelText("Cari"), { target: { value: "Demir Yapı" } });
    fireEvent.change(within(form).getByLabelText(/^Tutar/), { target: { value: "50.000" } });
    fireEvent.change(within(form).getByLabelText("Para birimi"), { target: { value: "TRY" } });
    fireEvent.change(within(form).getByLabelText("Vade"), { target: { value: "2025-02-01" } });
    fireEvent.submit(form);
    await waitFor(() => expect(addCekSenet).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(getCashRadar.mock.calls.length).toBeGreaterThan(1));
  });

  it("a cancelled cheque asks the briefing again with the radar: no screen keeps the old first-gap week (prova 11)", async () => {
    getCekSenet.mockResolvedValue(listing([item()]));
    cancelCekSenet.mockResolvedValue(undefined);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const spy = vi.spyOn(client, "invalidateQueries");
    render(<QueryClientProvider client={client}><CekSenetPage /></QueryClientProvider>);
    fireEvent.click(await screen.findByRole("button", { name: "İptal et" }));
    fireEvent.change(screen.getByLabelText("İptal gerekçesi"), { target: { value: "Yanlış girildi" } });
    fireEvent.click(screen.getByRole("button", { name: "İptali kaydet" }));
    await waitFor(() => expect(cancelCekSenet).toHaveBeenCalled());
    await waitFor(() => {
      const keys = spy.mock.calls.map((c) => JSON.stringify((c[0] as { queryKey: unknown }).queryKey));
      expect(keys).toContain(JSON.stringify(["cash-radar"]));
      expect(keys).toContain(JSON.stringify(["monday-briefing"]));
    });
  });

  it("cancel asks for a reason and sends it; a reader gets no cancel button", async () => {
    getCekSenet.mockResolvedValue(listing([item()]));
    cancelCekSenet.mockResolvedValue(undefined);
    const first = show();
    fireEvent.click(await screen.findByRole("button", { name: "İptal et" }));
    fireEvent.change(screen.getByLabelText("İptal gerekçesi"), { target: { value: "Yanlış girildi" } });
    fireEvent.click(screen.getByRole("button", { name: "İptali kaydet" }));
    await waitFor(() => expect(cancelCekSenet).toHaveBeenCalledWith("i1", "Yanlış girildi"));
    first.unmount();
    getCekSenet.mockResolvedValue(listing([item()], { can_edit: false }));
    show();
    await screen.findByText(/Tedarikçi AS/);
    expect(screen.queryByRole("button", { name: "İptal et" })).toBeNull();
  });
});

describe("what the page may say", () => {
  it("never predicts a bounce and never gives advice", () => {
    const all = JSON.stringify(tr.cekSenet).toLowerCase();
    for (const word of ["karşılıksız", "risk", "garanti", "tavsiye", "önerilir", "yetmez", "yetmeyecek", "kesin", "büyük", "fazla", "aşıyor", "yeterli"]) {
      expect(all.includes(word), word).toBe(false);
    }
  });
});

describe("the line on /bu-hafta", () => {
  const showLine = () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(<QueryClientProvider client={client}><CekSenetLine /></QueryClientProvider>);
  };

  it("counts the cheques and notes due this week, and says when it cannot", async () => {
    getCekSenet.mockResolvedValue(listing([
      item({ id: "a" }), item({ id: "b", status: "due_today" }), item({ id: "c", status: "matched", group: "matched" }), item({ id: "d", group: "overdue" }),
    ]));
    const first = showLine();
    expect(await screen.findByText("Bu hafta vadesi gelen çek/senet: 2 adet")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Çek ve senetleri aç" }).getAttribute("href")).toBe("/cek-senet");
    first.unmount();
    getCekSenet.mockRejectedValue(new Error("boom"));
    showLine();
    expect(await screen.findByText("Çek/senet bilgisi okunamadı.")).toBeTruthy();
  });

  it("draws nothing for a read-only member, and asks nothing", async () => {
    sessionRole = "viewer";
    const { container } = showLine();
    await new Promise((r) => setTimeout(r, 50));
    expect(getCekSenet).not.toHaveBeenCalled();
    expect(container.textContent).toBe("");
  });

  it("draws nothing, not an error, when the server refuses with 403, and does not retry", async () => {
    getCekSenet.mockRejectedValue(clientError(403)); // as the shared client throws it: a status, no `.response`
    const { container } = showLine();
    await waitFor(() => expect(getCekSenet).toHaveBeenCalledTimes(1));
    await new Promise((r) => setTimeout(r, 50));
    expect(container.textContent).toBe("");
    expect(getCekSenet).toHaveBeenCalledTimes(1);
  });
});
