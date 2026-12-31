/**
 * A text PDF that shows several accounts and names no currency: one choice per account block (or one for the whole file, said
 * plainly). Nothing is pre-selected or sent before the person presses the button; a block whose balances do not hold together
 * cannot be answered here; an answer can be taken back.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { clientError, heldNoCurrencyFixture, heldRowsSpies, renderWithQuery } from "./dashboard-mocks";

vi.mock("@/lib/api/heldRows", async () => (await import("./dashboard-mocks")).heldRowsModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("") }));
vi.mock("next-auth/react", () => ({ useSession: () => ({ status: "authenticated", data: { user: { role: "owner" } } }) }));

import BekleyenKayitlarPage from "@/app/(dashboard)/bekleyen-kayitlar/page";

const { listHeldRows, getBaseCurrency, listCurrencyGroups, answerCurrencyGroup, undoCurrencyGroup } = heldRowsSpies;

const ok = { state: "ok", reason: null };
const group = (no: number, over: Record<string, unknown> = {}) => ({
  no, title: null, rows: 12, first_date: "2026-03-01", last_date: "2026-03-31", samples: ["Maaş ödemesi", "Kira"], chain: ok, ...over,
});
const file = (over: Record<string, unknown> = {}) => ({
  job_id: "j1", filename: "ekstre.pdf", whole_file: false, groups: [group(1), group(2, { title: "Dolar Hesabı", rows: 7 })], ...over,
});

beforeEach(() => {
  for (const fn of [listHeldRows, getBaseCurrency, listCurrencyGroups, answerCurrencyGroup, undoCurrencyGroup]) fn.mockClear();
  listHeldRows.mockResolvedValue([{ ...heldNoCurrencyFixture, reasons: ["currency_unreadable", "sheet_conflict"] }]);
  getBaseCurrency.mockResolvedValue({ currency: "TRY", confirmed: true, waiting_for_currency: 0 });
  answerCurrencyGroup.mockResolvedValue({ resolved: 7, currency: "USD", decision_ids: ["d1", "d2"], still_waiting_in_file: 5, figures_updated: false });
});

describe("Hesap bölümü başına para birimi seçimi", () => {
  it("offers one choice per block, preselects nothing and sends nothing until the person presses the button", async () => {
    listCurrencyGroups.mockResolvedValue([file()]);
    renderWithQuery(<BekleyenKayitlarPage />);
    const first = await screen.findByTestId("currency-group-1");
    const second = screen.getByTestId("currency-group-2");
    expect(within(first).getByText("1. bölüm")).toBeInTheDocument();
    expect(within(second).getByText("2. bölüm: Dolar Hesabı")).toBeInTheDocument();
    for (const box of [first, second]) {
      expect(within(box).getByRole("combobox")).toHaveValue("");
      expect(within(box).getByRole("button", { name: /^Evet, \d+ satırın hepsi/ })).toBeDisabled();
    }
    expect(screen.getByText(/farklı para birimleri hiçbir zaman birbirine eklenmez/)).toBeInTheDocument();
    expect(answerCurrencyGroup).not.toHaveBeenCalled();
  });

  it("applies the choice to that block only", async () => {
    listCurrencyGroups.mockResolvedValue([file()]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    const second = await screen.findByTestId("currency-group-2");
    await user.selectOptions(within(second).getByRole("combobox"), "USD");
    await user.click(within(second).getByRole("button", { name: "Evet, 7 satırın hepsi USD" }));
    await waitFor(() => expect(answerCurrencyGroup).toHaveBeenCalledTimes(1));
    expect(answerCurrencyGroup).toHaveBeenCalledWith("j1", 2, "USD");
  });

  it("takes a typed currency code for a currency that is not in the list", async () => {
    listCurrencyGroups.mockResolvedValue([file()]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    const first = await screen.findByTestId("currency-group-1");
    await user.selectOptions(within(first).getByRole("combobox"), "Başka bir para birimi");
    const button = within(first).getByRole("button", { name: /^Evet, 12 satırın hepsi/ });
    expect(button).toBeDisabled();
    await user.type(within(first).getByLabelText("Üç harfli kod (örneğin CHF)"), "chf");
    await user.click(within(first).getByRole("button", { name: "Evet, 12 satırın hepsi CHF" }));
    await waitFor(() => expect(answerCurrencyGroup).toHaveBeenCalledWith("j1", 1, "CHF"));
  });

  it("says plainly that a whole-file choice gives every row the same currency", async () => {
    listCurrencyGroups.mockResolvedValue([file({ whole_file: true, groups: [group(0, { rows: 27 })] })]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    const box = await screen.findByTestId("currency-group-0");
    expect(within(box).getByText(/27 satırın TAMAMINA uygulanır: bütün satırlar aynı para birimini alır/)).toBeInTheDocument();
    await user.selectOptions(within(box).getByRole("combobox"), "EUR");
    await user.click(within(box).getByRole("button", { name: "Evet, dosyadaki 27 satırın hepsi EUR" }));
    await waitFor(() => expect(answerCurrencyGroup).toHaveBeenCalledWith("j1", 0, "EUR"));
  });

  it("offers no choice for a block whose balances do not hold together, and says why", async () => {
    const reason = "Bu bölümdeki bakiyeler birbirini tutmuyor; satırlar tek bir hesaba ait görünmüyor.";
    listCurrencyGroups.mockResolvedValue([file({ groups: [group(1), group(2, { chain: { state: "broken", reason } })] })]);
    renderWithQuery(<BekleyenKayitlarPage />);
    const broken = await screen.findByTestId("currency-group-2");
    expect(within(broken).queryByRole("combobox")).not.toBeInTheDocument();
    expect(within(broken).getByText(reason)).toBeInTheDocument();
    expect(within(broken).getByText(/tek tek yanıtlayabilirsiniz/)).toBeInTheDocument();
    expect(within(screen.getByTestId("currency-group-1")).getByRole("combobox")).toBeInTheDocument();
  });

  it("shows the server's plain refusal when the answer is refused, and nothing is reported as done", async () => {
    answerCurrencyGroup.mockRejectedValue(clientError(409, "Bu bölümdeki bakiyeler birbirini tutmuyor.")); // as the shared client throws it
    listCurrencyGroups.mockResolvedValue([file()]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    const first = await screen.findByTestId("currency-group-1");
    await user.selectOptions(within(first).getByRole("combobox"), "TRY");
    await user.click(within(first).getByRole("button", { name: "Evet, 12 satırın hepsi TRY" }));
    expect(await screen.findByText("Bu bölümdeki bakiyeler birbirini tutmuyor.")).toBeInTheDocument();
    expect(screen.queryByTestId("currency-group-done")).not.toBeInTheDocument();
  });

  it("can take the answer back with one button", async () => {
    listCurrencyGroups.mockResolvedValue([file()]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    const second = await screen.findByTestId("currency-group-2");
    await user.selectOptions(within(second).getByRole("combobox"), "USD");
    await user.click(within(second).getByRole("button", { name: "Evet, 7 satırın hepsi USD" }));
    expect(await screen.findByText(/7 satır için USD seçiminiz kaydedildi\. Tutarlar henüz değişmedi: bu dosyada yanıt bekleyen 5 satır daha var/)).toBeInTheDocument();
    expect(screen.queryByText(/kabul edildi/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Geri al" }));
    await waitFor(() => expect(undoCurrencyGroup).toHaveBeenCalledWith(["d1", "d2"]));
    expect(await screen.findByText("Cevap geri alındı; satırlar yeniden soruluyor.")).toBeInTheDocument();
  });

  const answerOnce = async () => {
    listCurrencyGroups.mockResolvedValue([file()]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    const second = await screen.findByTestId("currency-group-2");
    await user.selectOptions(within(second).getByRole("combobox"), "USD");
    await user.click(within(second).getByRole("button", { name: "Evet, 7 satırın hepsi USD" }));
  };

  it("says the figures were updated only when the ledger took the file in", async () => {
    answerCurrencyGroup.mockResolvedValue({ resolved: 7, currency: "USD", decision_ids: ["d1"], still_waiting_in_file: 0, figures_updated: true });
    await answerOnce();
    expect(await screen.findByText("7 satır USD olarak kabul edildi; tutarlara işlendi.")).toBeInTheDocument();
  });

  it("does not claim the figures moved when nothing waits but the file still needs another approval", async () => {
    answerCurrencyGroup.mockResolvedValue({ resolved: 7, currency: "USD", decision_ids: ["d1"], still_waiting_in_file: 0, figures_updated: false });
    await answerOnce();
    expect(await screen.findByText(/bu dosya başka bir onay bekliyor/)).toBeInTheDocument();
    expect(screen.queryByText(/tutarlara işlendi/)).not.toBeInTheDocument();
  });
});
