/**
 * "Müşteri kartı": receivables per currency (never mixed), the measured payment facts with their sample size and the
 * stated payment day, a too-small sample said as such, the owner's contact details (validated by the server, edited by
 * owner/admin/cfo), and the same-customer mark that needs a confirmation and combines nothing by itself.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQuery } from "./dashboard-mocks";
import { cardFixture } from "./helpers/customer-fixtures";

const getCustomerCard = vi.fn();
const saveCustomerContact = vi.fn();
const deleteCustomerContact = vi.fn();
const linkCustomers = vi.fn();
const unlinkCustomers = vi.fn();
const getReceivableChases = vi.fn();

vi.mock("@/lib/api/customers", () => ({
  getCustomerCard: (...a: unknown[]) => getCustomerCard(...a),
  saveCustomerContact: (...a: unknown[]) => saveCustomerContact(...a),
  deleteCustomerContact: (...a: unknown[]) => deleteCustomerContact(...a),
  linkCustomers: (...a: unknown[]) => linkCustomers(...a),
  unlinkCustomers: (...a: unknown[]) => unlinkCustomers(...a),
  getCustomers: vi.fn(),
}));
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: (...a: unknown[]) => getReceivableChases(...a),
  markReceivableChased: vi.fn(),
  undoReceivableChase: vi.fn(),
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { CustomerCardView } from "@/components/musteri/CustomerCardView";

beforeEach(() => {
  for (const spy of [getCustomerCard, saveCustomerContact, deleteCustomerContact, linkCustomers, unlinkCustomers, getReceivableChases]) spy.mockReset();
  getReceivableChases.mockResolvedValue({ can_mark: true, marks: [], customer_delays: [] });
  getCustomerCard.mockResolvedValue(cardFixture());
});

describe("the card", () => {
  it("lists open receivables with their own currency, due state, source file and the name each record was written under", async () => {
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const open = await screen.findByTestId("card-open");
    const rows = within(open).getAllByTestId("open-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Fatura no F-1");
    expect(rows[0]).toHaveTextContent("33 gün gecikmiş");
    expect(rows[0]).toHaveTextContent("Kayıttaki ad: MAVİ TEKSTİL AS");
    expect(rows[0]).toHaveTextContent("Kaynak: satis-ekim.xlsx (2 Kasım 2026 tarihinde yüklendi)");
    expect(rows[0]).toHaveTextContent("tutar ödenmemiş kalandır");
    expect(rows[1]).toHaveTextContent("fatura numarası kayıtta yok");
    expect(rows[1]).toHaveTextContent("vade tarihi kayıtta yok");
    // A row with no recorded file says nothing of its own; the section says it once.
    expect(rows[1]).not.toHaveTextContent("Kaynak dosya kayıtlı değil");
    expect(within(open).getAllByText(/1 satırın kaynak dosyası kayıtlı değil/)).toHaveLength(1);
    // Two currencies: two totals, never one sum, and the note says so.
    const totals = within(within(open).getByTestId("totals")).getAllByRole("listitem");
    expect(totals).toHaveLength(2);
    expect(totals[0]).toHaveTextContent("₺1.200,00");
    expect(totals[1]).toHaveTextContent("$50,00");
    expect(within(open).getByText(/birbirine eklenmez/)).toBeInTheDocument();
    expect(within(open).getByText(/satır numarası kayıtlarda tutulmuyor/)).toBeInTheDocument();
  });

  it("says the measured facts with the sample size, the period and which date is used, and no verdict", async () => {
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const box = await screen.findByTestId("card-behaviour");
    expect(within(box).getByTestId("behaviour-facts")).toHaveTextContent(
      "Son 12 ayda kapanan 14 alacağın 9 tanesi vadesinde ya da önce, 5 tanesi vadeden sonra ödendi. Geç ödenenlerde ortanca gecikme 12 gün (en uzun 41 gün).",
    );
    expect(box).toHaveTextContent("Örneklem: 14 kapanmış alacak");
    expect(box).toHaveTextContent("15 Aralık 2025 – 15 Aralık 2026");
    expect(box).toHaveTextContent("son onaylı banka eşleşmesinin tarihi");
    expect(box).toHaveTextContent("müşteri hakkında bir değerlendirme değildir");
    expect(box.innerHTML).not.toMatch(/text-(red|green|destructive)|bg-(red|green)/);
    expect(screen.queryByText(/risk|puan|kötü|güvenilir/i)).toBeNull();
  });

  it("says there are not enough records instead of a figure when the sample is too small", async () => {
    getCustomerCard.mockResolvedValue(cardFixture({
      behaviour: { ...cardFixture().behaviour, closed_in_period: 3, measured: 2, enough: false, on_time: null, late: null, median_delay_days: null, longest_delay_days: null, not_measured_no_due_date: 1, closed_without_match: 2 },
    }));
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const box = await screen.findByTestId("card-behaviour");
    expect(within(box).getByTestId("behaviour-too-few")).toHaveTextContent("Ölçmek için yeterli kayıt yok: son 12 ayda vadesi ve onaylı banka eşleşmesi olan 2 kapanmış alacak var; en az 3 gerekir.");
    expect(within(box).queryByTestId("behaviour-facts")).toBeNull();
    expect(box).toHaveTextContent("1 kapanmış alacağın vade tarihi kayıtta olmadığından ölçüme girmedi.");
    expect(box).toHaveTextContent("2 kapanmış alacakta onaylı banka eşleşmesi yok");
  });

  it("says nobody paid late rather than printing an empty median", async () => {
    getCustomerCard.mockResolvedValue(cardFixture({ behaviour: { ...cardFixture().behaviour, on_time: 14, late: 0, median_delay_days: null, longest_delay_days: null } }));
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    expect(await screen.findByTestId("behaviour-facts")).toHaveTextContent("Geç ödenen alacak yok.");
  });

  it("shows collected items with the payment day, the delay, and both files", async () => {
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const row = within(await screen.findByTestId("card-collected")).getByTestId("closed-row");
    expect(row).toHaveTextContent("Ödeme günü: 22 Eylül 2026");
    expect(row).toHaveTextContent("12 gün geç");
    expect(row).toHaveTextContent("Banka dosyası: banka-eylul.csv");
    expect(row).toHaveTextContent("Kaynak: satis-eylul.xlsx");
  });

  it("shows promises, prepared drafts (never 'sent') and the decisions", async () => {
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    expect(await screen.findByTestId("promises-summary")).toHaveTextContent("Verilen söz: 1 · sözünde ödenen: 0 · söz tarihinden sonra ödenen: 0 · tarihi geçip hâlâ açık: 1 · tarihi gelmemiş: 0");
    expect(screen.getByTestId("promise-row")).toHaveTextContent("söz tarihi geçti, alacak hâlâ açık");
    expect(screen.getByTestId("reminder-row")).toHaveTextContent("12 Aralık 2026 · Nazik hatırlatma · 1 kalem");
    expect(screen.getByTestId("card-reminders")).toHaveTextContent("Tiphys bilemez");
    expect(screen.getByTestId("decision-row")).toHaveTextContent("Sahibin beyanı");
    expect(screen.getByTestId("decision-row")).toHaveTextContent("Arandı");
  });

  it("lists the spellings that make up the card", async () => {
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const list = await screen.findByTestId("spellings");
    expect(list).toHaveTextContent("Mavi Tekstil A.Ş. (3 kayıt)");
    expect(list).toHaveTextContent("MAVİ TEKSTİL AS (1 kayıt)");
  });
});

describe("contact details", () => {
  it("saves what the owner types, and shows the number the WhatsApp link will use", async () => {
    saveCustomerContact.mockResolvedValue({});
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const section = await screen.findByTestId("card-contact");
    expect(section).toHaveTextContent("Bu müşteri için iletişim bilgisi kayıtlı değil.");
    await userEvent.click(within(section).getByRole("button", { name: "İletişim bilgisi ekle" }));
    await userEvent.type(within(section).getByLabelText("E-posta"), "ayse@mavi.com");
    await userEvent.type(within(section).getByLabelText(/^Telefon/), "0532 111 22 33");
    await userEvent.type(within(section).getByLabelText("Yetkili adı"), "Ayşe Hanım");
    await userEvent.click(within(section).getByRole("button", { name: "Kaydet" }));
    await waitFor(() => expect(saveCustomerContact).toHaveBeenCalledWith("n0123456789ab", { email: "ayse@mavi.com", phone: "0532 111 22 33", contact_person: "Ayşe Hanım", note: "" }));
  });

  it("shows what is held, who changed it and when, and the digits used for wa.me", async () => {
    getCustomerCard.mockResolvedValue(cardFixture({
      contact: { held: true, email: "ayse@mavi.com", phone: "905321112233", phone_display: "+90 532 111 22 33", contact_person: "Ayşe Hanım", note: null, updated_at: "2026-12-14T09:30:00+00:00", updated_by: "Ali Sahip", other_rows: 0 },
    }));
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const held = await screen.findByTestId("contact-held");
    expect(held).toHaveTextContent("ayse@mavi.com");
    expect(screen.getByTestId("contact-phone-used")).toHaveTextContent("wa.me/905321112233");
    expect(held).toHaveTextContent("Son değiştiren: Ali Sahip, 14 Aralık 2026");
  });

  it("shows the server's reason when the number is refused", async () => {
    saveCustomerContact.mockRejectedValue(Object.assign(new Error("Ülke kodu anlaşılamadı."), { status: 422 }));
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const section = await screen.findByTestId("card-contact");
    await userEvent.click(within(section).getByRole("button", { name: "İletişim bilgisi ekle" }));
    await userEvent.type(within(section).getByLabelText(/^Telefon/), "12345");
    await userEvent.click(within(section).getByRole("button", { name: "Kaydet" }));
    expect(await within(section).findByRole("alert")).toHaveTextContent("Ülke kodu anlaşılamadı.");
  });

  it("deletes only after a second, explicit confirmation", async () => {
    deleteCustomerContact.mockResolvedValue(undefined);
    getCustomerCard.mockResolvedValue(cardFixture({ contact: { held: true, email: "a@b.com", phone: null, phone_display: null, contact_person: null, note: null, updated_at: "2026-12-14T09:30:00+00:00", updated_by: null, other_rows: 0 } }));
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const section = await screen.findByTestId("card-contact");
    await userEvent.click(within(section).getByRole("button", { name: "İletişim bilgilerini sil" }));
    expect(deleteCustomerContact).not.toHaveBeenCalled();
    await userEvent.click(within(section).getByRole("button", { name: "Evet, sil" }));
    await waitFor(() => expect(deleteCustomerContact).toHaveBeenCalledWith("n0123456789ab"));
  });

  it("is read-only for a role that may not edit", async () => {
    getCustomerCard.mockResolvedValue(cardFixture({ can_edit: false }));
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const section = await screen.findByTestId("card-contact");
    expect(within(section).queryByRole("button", { name: "İletişim bilgisi ekle" })).toBeNull();
    expect(section).toHaveTextContent("yalnızca sahip, yönetici ve CFO değiştirebilir");
  });
});

describe("similar names", () => {
  const similar = [{ key: "n9999999999zz", name: "Mavi Tekstil San. ve Tic. Ltd.", spellings: ["Mavi Tekstil San. ve Tic. Ltd."], item_count: 2 }];

  it("offers a link to each and combines nothing until the owner confirms", async () => {
    linkCustomers.mockResolvedValue({ id: "l1", key: "n0123456789ab" });
    getCustomerCard.mockResolvedValue(cardFixture({ similar }));
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const box = await screen.findByTestId("similar");
    expect(box).toHaveTextContent("Benzer adla başka kayıtlar var: Mavi Tekstil San. ve Tic. Ltd.");
    expect(within(box).getByRole("link", { name: /Mavi Tekstil San\. ve Tic\. Ltd\. kartını aç/ })).toHaveAttribute("href", "/musteriler/n9999999999zz");
    await userEvent.click(within(box).getByRole("button", { name: "Aynı müşteri olarak işaretle" }));
    expect(linkCustomers).not.toHaveBeenCalled();
    expect(within(box).getByRole("alertdialog")).toHaveTextContent("hiçbir kayıt değişmez");
    await userEvent.click(within(box).getByRole("button", { name: "Evet, birleştir" }));
    await waitFor(() => expect(linkCustomers).toHaveBeenCalledWith("n0123456789ab", "n9999999999zz"));
  });

  it("can take a combination back", async () => {
    unlinkCustomers.mockResolvedValue(undefined);
    getCustomerCard.mockResolvedValue(cardFixture({ links: [{ id: "l1", name_a: "Mavi AŞ", name_b: "Mavi Tekstil Ltd.", on: "2026-12-10", by: "Ali Sahip" }] }));
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const box = await screen.findByTestId("links");
    expect(box).toHaveTextContent("Mavi AŞ + Mavi Tekstil Ltd. · 10 Aralık 2026");
    fireEvent.click(within(box).getByRole("button", { name: "Ayır" }));
    await waitFor(() => expect(unlinkCustomers).toHaveBeenCalledWith("l1"));
  });

  it("does not offer the mark to a role that may not edit", async () => {
    getCustomerCard.mockResolvedValue(cardFixture({ similar, can_edit: false }));
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    const box = await screen.findByTestId("similar");
    expect(within(box).queryByRole("button", { name: "Aynı müşteri olarak işaretle" })).toBeNull();
    expect(within(box).getByRole("link", { name: /kartını aç/ })).toBeInTheDocument();
  });
});

describe("who may read it", () => {
  it("tells a role that may not read cards so, and makes no request the server would refuse", async () => {
    getReceivableChases.mockResolvedValue({ can_mark: false, marks: [], customer_delays: [] });
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    expect(await screen.findByTestId("no-permission")).toBeInTheDocument();
    expect(getCustomerCard).not.toHaveBeenCalled();
  });

  it("says a customer is not found for a 404 and offers no retry", async () => {
    getCustomerCard.mockRejectedValue(Object.assign(new Error("x"), { status: 404 }));
    renderWithQuery(<CustomerCardView routeKey="nope" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Bu müşteri bulunamadı.");
    expect(screen.queryByRole("button", { name: "Yeniden dene" })).toBeNull();
  });

  it("offers a retry for any other failure", async () => {
    getCustomerCard.mockRejectedValueOnce(Object.assign(new Error("x"), { status: 500 })).mockResolvedValue(cardFixture());
    renderWithQuery(<CustomerCardView routeKey="o1" />);
    await userEvent.click(await screen.findByRole("button", { name: "Yeniden dene" }));
    expect(await screen.findByTestId("card-open")).toBeInTheDocument();
  });
});
