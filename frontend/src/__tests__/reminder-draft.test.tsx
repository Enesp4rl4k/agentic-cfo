/**
 * "Tahsilat hatırlatması taslağı": the owner edits the text and what is copied or put in a link is that text; links are
 * encoded and carry no recipient the record does not hold; a promise still ahead holds the draft back; several customers
 * are stepped through one by one; a role that may not prepare drafts is told so. Nothing here sends anything.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQuery } from "./dashboard-mocks";

const getReminderCustomers = vi.fn();
const getReminderDraft = vi.fn();
const recordReminderPrepared = vi.fn();
const getReceivableChases = vi.fn();

// The radar is read for held open invoices (never "no customer" while an answer is pending): mocked like every API module.
vi.mock("@/lib/api/ledger", () => ({ getCashRadar: () => Promise.resolve({ currency: "TRY", held_open_invoices: null, ledger_update: null }) }));
vi.mock("@/lib/api/reminder-drafts", () => ({
  getReminderCustomers: (...a: unknown[]) => getReminderCustomers(...a),
  getReminderDraft: (...a: unknown[]) => getReminderDraft(...a),
  recordReminderPrepared: (...a: unknown[]) => recordReminderPrepared(...a),
}));
vi.mock("@/lib/api/receivable-chase", () => ({ getReceivableChases: (...a: unknown[]) => getReceivableChases(...a) }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { ReminderDraftPanel } from "@/components/bu-hafta/ReminderDraftPanel";
import { ReminderSection } from "@/components/bu-hafta/ReminderSection";

const BODY = "Sayın Mavi AŞ Yetkilisi,\n\nÖdeme için bir tarih bildirir misiniz?\n\nSaygılarımızla,\nÖrnek Ltd.";
const draft = (over: Record<string, unknown> = {}) => ({
  customer: "Mavi AŞ", open_item_id: "i1", company: "Örnek Ltd.", tone: "nazik", subject: "Vadesi geçen ödemeler hakkında: Örnek Ltd.",
  body: BODY, full_table: null, listed: 2, hidden: 0, item_count: 2,
  totals: [{ currency: "TRY", count: 1, amount_cents: 120_000 }, { currency: "USD", count: 1, amount_cents: 5_000 }],
  basis: [
    { id: "a", document_no: "F-1", issue_date: "2026-10-01", due_date: "2026-11-12", days_overdue: 33, amount_cents: 120_000, paid_cents: 0, currency: "TRY", description: null, payment_note: null, in_message: true },
    { id: "b", document_no: null, issue_date: "2026-10-05", due_date: "2026-12-01", days_overdue: 14, amount_cents: 5_000, paid_cents: 0, currency: "USD", description: null, payment_note: null, in_message: true },
  ],
  basis_truncated: false, promise: { state: "none", dates: [], suggested: true },
  unknowns: [{ code: "document_no_missing", count: 1 }, { code: "contact_not_held", count: 1 }, { code: "dispute_not_tracked", count: 1 }],
  contact: { email: null, phone: null }, history: [], ...over,
});
const customer = (name: string, id: string, over: Record<string, unknown> = {}) => ({
  customer: name, open_item_id: id, item_count: 2, totals: [{ currency: "TRY", count: 2, amount_cents: 300_000 }], max_days_overdue: 33,
  promise: { state: "none", dates: [], suggested: true }, last_prepared: null, ...over,
});

let written: string[] = [];
beforeEach(() => {
  written = [];
  getReminderCustomers.mockReset();
  getReceivableChases.mockReset().mockResolvedValue({ can_mark: true, marks: [], customer_delays: [] });
  getReminderDraft.mockReset().mockImplementation(async (id: string, tone: string) => draft({ open_item_id: id, tone }));
  recordReminderPrepared.mockReset().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: vi.fn(async (text: string) => { written.push(text); }) } });
});

describe("the draft panel", () => {
  it("copies the text as edited and notes that it was prepared and copied", async () => {
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    const box = (await screen.findByLabelText(/Mesaj metni/)) as HTMLTextAreaElement;
    expect(box.value).toBe(BODY);
    fireEvent.change(box, { target: { value: "Merhaba, kısa bir not düzenledim." } });
    await userEvent.click(screen.getByRole("button", { name: "Metni kopyala" }));
    await waitFor(() => expect(written).toEqual(["Merhaba, kısa bir not düzenledim."]));
    await waitFor(() => expect(recordReminderPrepared).toHaveBeenCalledWith("i1", "nazik", "copied"));
    expect(await screen.findByRole("button", { name: "Kopyalandı" })).toBeTruthy();
  });

  it("builds the mail and WhatsApp links from the edited text, encoded, with no recipient or number guessed", async () => {
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    const box = (await screen.findByLabelText(/Mesaj metni/)) as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: "Çağlar & Şahin: %5\nSaygılar" } });
    const mail = screen.getByRole("link", { name: "E-posta uygulamasında aç" }).getAttribute("href") ?? "";
    expect(mail.startsWith("mailto:?subject=")).toBe(true);
    expect(new URLSearchParams(mail.slice("mailto:?".length)).get("body")).toBe("Çağlar & Şahin: %5\nSaygılar");
    expect(mail).not.toMatch(/[ \n]/);
    const wa = screen.getByRole("link", { name: "WhatsApp'ta aç" });
    expect(wa.getAttribute("href")).toBe(`https://wa.me/?text=${encodeURIComponent("Çağlar & Şahin: %5\nSaygılar")}`);
    expect(wa.getAttribute("target")).toBe("_blank");
    expect(wa.getAttribute("rel")).toContain("noopener");
    await userEvent.click(wa);
    await waitFor(() => expect(recordReminderPrepared).toHaveBeenCalledWith("i1", "nazik", "whatsapp_opened"));
  });

  it("puts a recipient into the links only when the record holds one", async () => {
    getReminderDraft.mockResolvedValue(draft({ contact: { email: "ayse@ornek.com", phone: "+90 532 000 00 00" } }));
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    await screen.findByLabelText(/Mesaj metni/);
    expect(screen.getByRole("link", { name: "E-posta uygulamasında aç" }).getAttribute("href")).toMatch(/^mailto:ayse%40ornek\.com\?/);
    expect(screen.getByRole("link", { name: "WhatsApp'ta aç" }).getAttribute("href")).toMatch(/^https:\/\/wa\.me\/905320000000\?/);
  });

  it("asks for the other tone and shows what the draft rests on, what is unknown, and no ISO dates", async () => {
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    await screen.findByLabelText(/Mesaj metni/);
    await userEvent.click(screen.getByRole("button", { name: "İkinci hatırlatma" }));
    await waitFor(() => expect(getReminderDraft).toHaveBeenCalledWith("i1", "ikinci"));
    const basis = await screen.findByTestId("reminder-basis");
    expect(basis.textContent).toContain("Fatura no F-1");
    expect(basis.textContent).toContain("fatura numarası kayıtta yok");
    expect(basis.textContent).toContain("12 Kasım 2026");
    expect(basis.textContent).toContain("₺1.200,00");
    expect(basis.textContent).toContain("$50,00");
    expect(screen.getByTestId("reminder-unknowns").textContent).toContain("itirazlı ya da anlaşmazlıkta olup olmadığı kayıtlarda tutulmuyor");
    expect(document.body.textContent).not.toMatch(/\d{4}-\d{2}-\d{2}/);
  });

  it("holds the draft back while a promised day is ahead, and shows it on request", async () => {
    getReminderDraft.mockResolvedValue(draft({ promise: { state: "upcoming", dates: ["2026-12-20"], suggested: false } }));
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    const note = await screen.findByTestId("reminder-promise");
    expect(note.textContent).toContain("20 Aralık 2026 için söz verilmiş");
    expect(screen.queryByLabelText(/Mesaj metni/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Yine de taslağı göster" }));
    expect(await screen.findByLabelText(/Mesaj metni/)).toBeTruthy();
  });

  it("says a passed promise as a fact, and an empty customer has no draft", async () => {
    getReminderDraft.mockResolvedValue(draft({ promise: { state: "passed", dates: ["2026-12-10"], suggested: true } }));
    const first = renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    expect((await screen.findByTestId("reminder-promise")).textContent).toContain("10 Aralık 2026 için söz verilmişti");
    first.unmount();
    getReminderDraft.mockResolvedValue(draft({ item_count: 0, body: null, subject: null, basis: [], totals: [] }));
    renderWithQuery(<ReminderDraftPanel itemId="i2" />);
    expect(await screen.findByText(/vadesi geçmiş alacak yok; taslak çıkarılmadı/)).toBeTruthy();
  });

  it("shows the full table when the message is capped, and lists the prepared reminders without ever saying sent", async () => {
    getReminderDraft.mockResolvedValue(draft({
      hidden: 5, listed: 10, item_count: 15, full_table: "Fatura no\tVade tarihi\tGecikme (gün)\tTutar\nF-1\t12 Kasım 2026\t33\t₺10,00\n—\t12 Kasım 2026\t33\t₺10,00",
      history: [{ id: "h1", on: "2026-12-14", tone: "nazik", action: "copied", item_count: 2, totals: [], by: "Ayşe" }],
    }));
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    const table = await screen.findByTestId("reminder-table");
    expect(within(table).getByText("F-1")).toBeTruthy();
    await userEvent.click(within(table).getByRole("button", { name: "Tabloyu kopyala" }));
    await waitFor(() => expect(written[0]).toContain("Fatura no\tVade tarihi"));
    const history = screen.getByTestId("reminder-history").textContent ?? "";
    expect(history).toContain("14 Aralık 2026 · Nazik hatırlatma · 2 kalem · taslak hazırlandı, kopyalandı · Ayşe");
    expect(history.toLowerCase()).not.toContain("gönderildi");
  });

  it("answers a role that may not prepare drafts with the permission sentence", async () => {
    getReminderDraft.mockRejectedValue(Object.assign(new Error("no"), { status: 403 }));
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
  });

  it("a draft that could not be loaded can be asked for again", async () => {
    getReminderDraft.mockRejectedValueOnce(Object.assign(new Error("boom"), { status: 500 }));
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    expect(await screen.findByText("Taslak yüklenemedi")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Yeniden dene" }));
    expect((await screen.findAllByRole("textbox")).length).toBeGreaterThan(0);
    expect(screen.queryByText("Taslak yüklenemedi")).toBeNull();
  });
});

describe("the customers section", () => {
  it("lists customers, marks the one whose promise is ahead, and steps through the ticked ones one by one", async () => {
    getReminderCustomers.mockResolvedValue([
      customer("Mavi AŞ", "i1"), customer("Sarı AŞ", "i2"),
      customer("Yeşil AŞ", "i3", { promise: { state: "upcoming", dates: ["2026-12-20"], suggested: false }, last_prepared: { on: "2026-12-14", tone: "ikinci", action: "copied" } }),
    ]);
    renderWithQuery(<ReminderSection />);
    expect(await screen.findByText("Yeşil AŞ")).toBeTruthy();
    expect(screen.getByText(/Söz tarihi henüz gelmedi; şimdilik hatırlatma önerilmez/)).toBeTruthy();
    expect(screen.getByText(/Son hazırlanan: 14 Aralık 2026, İkinci hatırlatma/)).toBeTruthy();
    await userEvent.click(screen.getByLabelText("Mavi AŞ için taslak seç"));
    await userEvent.click(screen.getByLabelText("Sarı AŞ için taslak seç"));
    await userEvent.click(screen.getByRole("button", { name: "Seçilenler için taslakları sırayla aç" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("1 / 2. müşteri")).toBeTruthy();
    expect(await within(dialog).findByLabelText(/Mesaj metni/)).toBeTruthy();
    expect(getReminderDraft).toHaveBeenCalledWith("i1", "nazik");
    await userEvent.click(within(dialog).getByRole("button", { name: "Sonraki müşteri" }));
    expect(within(dialog).getByText("2 / 2. müşteri")).toBeTruthy();
    await waitFor(() => expect(getReminderDraft).toHaveBeenCalledWith("i2", "nazik"));
    expect(within(dialog).getByRole("button", { name: "Bitir" })).toBeTruthy();
    expect(recordReminderPrepared).not.toHaveBeenCalled();   // stepping on prepares and sends nothing
  });

  it("says so when no customer has an overdue receivable", async () => {
    getReminderCustomers.mockResolvedValue([]);
    renderWithQuery(<ReminderSection />);
    expect(await screen.findByText(/Vadesi geçmiş alacağı olan müşteri yok/)).toBeTruthy();
  });

  it("tells a read-only member they have no permission instead of an empty list", async () => {
    getReceivableChases.mockResolvedValue({ can_mark: false, marks: [], customer_delays: [] });
    renderWithQuery(<ReminderSection />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(getReminderCustomers).not.toHaveBeenCalled();   // no request that could only come back 403
    expect(screen.queryByText(/Vadesi geçmiş alacağı olan müşteri yok/)).toBeNull();
  });
});
