/**
 * The reminder dialog takes its recipient from the customer card, says where it comes from, and behaves as before
 * (empty links, a way to add the details) when the card holds nothing. Nothing here sends anything.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";

const getReminderDraft = vi.fn();
const recordReminderPrepared = vi.fn();

vi.mock("@/lib/api/reminder-drafts", () => ({
  getReminderCustomers: vi.fn(),
  getReminderDraft: (...a: unknown[]) => getReminderDraft(...a),
  recordReminderPrepared: (...a: unknown[]) => recordReminderPrepared(...a),
}));
vi.mock("@/lib/api/receivable-chase", () => ({ getReceivableChases: vi.fn(), markReceivableChased: vi.fn(), undoReceivableChase: vi.fn() }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { ReminderDraftPanel } from "@/components/bu-hafta/ReminderDraftPanel";

const draft = (contact: Record<string, unknown>) => ({
  customer: "Mavi AŞ", open_item_id: "i1", company: "Örnek Ltd.", tone: "nazik", subject: "Vadesi geçen ödemeler hakkında: Örnek Ltd.",
  body: "Sayın Mavi AŞ Yetkilisi,", full_table: null, listed: 1, hidden: 0, item_count: 1,
  totals: [{ currency: "TRY", count: 1, amount_cents: 120_000 }],
  basis: [{ id: "a", document_no: "F-1", issue_date: "2026-10-01", due_date: "2026-11-12", days_overdue: 33, amount_cents: 120_000, paid_cents: 0, currency: "TRY", description: null, payment_note: null, in_message: true }],
  basis_truncated: false, promise: { state: "none", dates: [], suggested: true }, unknowns: [], history: [], contact,
});

beforeEach(() => {
  getReminderDraft.mockReset();
  recordReminderPrepared.mockReset().mockResolvedValue(undefined);
});

describe("the recipient of a draft", () => {
  it("fills the e-mail and the WhatsApp number from the customer card and says so", async () => {
    getReminderDraft.mockResolvedValue(draft({ email: "ayse@mavi.com", phone: "905321112233", phone_display: "+90 532 111 22 33", contact_person: "Ayşe Hanım", from_card: true }));
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    const box = await screen.findByTestId("reminder-recipient");
    expect(box).toHaveTextContent("Alıcı: ayse@mavi.com (müşteri kartından)");
    expect(box).toHaveTextContent("WhatsApp numarası: +90 532 111 22 33 (müşteri kartından)");
    expect(box).toHaveTextContent("Yetkili: Ayşe Hanım (müşteri kartından)");
    expect(within(box).getByRole("link", { name: "Müşteri kartında düzenle" })).toHaveAttribute("href", "/musteriler/i1");
    expect(screen.getByRole("link", { name: "E-posta uygulamasında aç" }).getAttribute("href")).toMatch(/^mailto:ayse%40mavi\.com\?subject=/);
    expect(screen.getByRole("link", { name: "WhatsApp'ta aç" }).getAttribute("href")).toMatch(/^https:\/\/wa\.me\/905321112233\?text=/);
    expect(screen.getByText(/Tiphys hiçbir şey göndermez/)).toBeInTheDocument();
  });

  it("opens empty links and points at the card when it holds nothing", async () => {
    getReminderDraft.mockResolvedValue(draft({ email: null, phone: null }));
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    const box = await screen.findByTestId("reminder-recipient");
    expect(box).toHaveTextContent("Müşteri kartında alıcı bilgisi yok; alıcıyı siz seçersiniz.");
    expect(within(box).getByRole("link", { name: "İletişim bilgisi ekle" })).toHaveAttribute("href", "/musteriler/i1");
    expect(screen.getByRole("link", { name: "E-posta uygulamasında aç" }).getAttribute("href")).toMatch(/^mailto:\?subject=/);
    expect(screen.getByRole("link", { name: "WhatsApp'ta aç" }).getAttribute("href")).toMatch(/^https:\/\/wa\.me\/\?text=/);
  });

  it("fills only what the card holds", async () => {
    getReminderDraft.mockResolvedValue(draft({ email: "ayse@mavi.com", phone: null, from_card: true }));
    renderWithQuery(<ReminderDraftPanel itemId="i1" />);
    const box = await screen.findByTestId("reminder-recipient");
    expect(box).toHaveTextContent("Alıcı: ayse@mavi.com");
    expect(box).not.toHaveTextContent("WhatsApp numarası");
    expect(screen.getByRole("link", { name: "WhatsApp'ta aç" }).getAttribute("href")).toMatch(/^https:\/\/wa\.me\/\?text=/);
  });
});
