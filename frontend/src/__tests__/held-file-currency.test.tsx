/**
 * A file whose rows state no currency is ONE question: "Bu dosyadaki 27 satır TRY mi?". One click answers it for the whole
 * file; a file that mentions two currencies has no one-click answer; the rows of an answerable file are not also listed
 * one by one. The wording never promises more than the product does.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { heldNoCurrencyFixture, heldRowFixture, heldRowsSpies, renderWithQuery } from "./dashboard-mocks";

vi.mock("@/lib/api/heldRows", async () => (await import("./dashboard-mocks")).heldRowsModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("") }));
vi.mock("next-auth/react", () => ({ useSession: () => ({ status: "authenticated", data: { user: { role: "owner" } } }) }));

import BekleyenKayitlarPage from "@/app/(dashboard)/bekleyen-kayitlar/page";
import { tr } from "@/lib/i18n/messages/tr";

const { listHeldRows, getBaseCurrency, listCurrencyQuestions, answerFileCurrency, confirmBaseCurrency } = heldRowsSpies;

const question = (over: Record<string, unknown> = {}) => ({
  job_id: "j1", filename: "ekstre.xlsx", rows: 27, mentioned: ["TRY"], answerable: true, suggested: "TRY", fixed: true, ...over,
});

beforeEach(() => {
  for (const fn of [listHeldRows, getBaseCurrency, listCurrencyQuestions, answerFileCurrency, confirmBaseCurrency]) fn.mockClear();
  listHeldRows.mockResolvedValue([{ ...heldNoCurrencyFixture, reasons: ["currency_unreadable"] }]);
  getBaseCurrency.mockResolvedValue({ currency: null, confirmed: false, waiting_for_currency: 0 });
});

describe("the same answer can also set the company currency, only as a visible choice", () => {
  it("offers the box unticked while the company currency is open, and confirms it with the answer once ticked", async () => {
    listCurrencyQuestions.mockResolvedValue([question()]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    const box = await screen.findByRole("checkbox", { name: "Şirketimin para birimi de TRY olsun" });
    expect(box).not.toBeChecked();
    await user.click(box);
    expect(box).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Evet, 27 satırın hepsi TRY" }));
    await waitFor(() => expect(answerFileCurrency).toHaveBeenCalledWith("j1", "TRY"));
    await waitFor(() => expect(confirmBaseCurrency).toHaveBeenCalledWith("TRY", false));
  });

  it("changes nothing about the company currency when the box is left alone (nothing is pre-selected)", async () => {
    listCurrencyQuestions.mockResolvedValue([question()]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByRole("checkbox", { name: "Şirketimin para birimi de TRY olsun" });
    await user.click(screen.getByRole("button", { name: "Evet, 27 satırın hepsi TRY" }));
    await waitFor(() => expect(answerFileCurrency).toHaveBeenCalledWith("j1", "TRY"));
    expect(confirmBaseCurrency).not.toHaveBeenCalled();
  });

  it("offers nothing once the company currency is confirmed", async () => {
    getBaseCurrency.mockResolvedValue({ currency: "TRY", confirmed: true, waiting_for_currency: 0 });
    listCurrencyQuestions.mockResolvedValue([question()]);
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Bu dosyadaki 27 satır TRY mi?");
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });
});

describe("Dosya başına para birimi sorusu", () => {
  it("asks once for the file and sends one answer for all its rows", async () => {
    listCurrencyQuestions.mockResolvedValue([question()]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    expect(await screen.findByText("Bu dosyadaki 27 satır TRY mi?")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Evet, 27 satırın hepsi TRY" }));
    await waitFor(() => expect(answerFileCurrency).toHaveBeenCalledWith("j1", "TRY"));
  });

  it("does not list the rows of an answerable file one by one", async () => {
    listCurrencyQuestions.mockResolvedValue([question()]);
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Bu dosyadaki 27 satır TRY mi?");
    expect(screen.queryByRole("button", { name: "Olduğu gibi kabul et" })).not.toBeInTheDocument();
  });

  it("offers no other currency when the sheet itself names one", async () => {
    listCurrencyQuestions.mockResolvedValue([question()]);
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Bu dosyadaki 27 satır TRY mi?");
    expect(screen.queryByRole("button", { name: "Başka bir para birimi" })).not.toBeInTheDocument();
  });

  it("lets the person name another currency when the sheet names none", async () => {
    listCurrencyQuestions.mockResolvedValue([question({ mentioned: [], suggested: "TRY", fixed: false })]);
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    await user.click(await screen.findByRole("button", { name: "Başka bir para birimi" }));
    await user.type(document.getElementById("file-currency-j1") as HTMLElement, "usd");
    await user.click(screen.getByRole("button", { name: "Bu para birimini onayla" }));
    await waitFor(() => expect(answerFileCurrency).toHaveBeenCalledWith("j1", "USD"));
  });

  it("asks for a choice, with nothing pre-selected, when no currency is known at all", async () => {
    listCurrencyQuestions.mockResolvedValue([question({ mentioned: [], suggested: null, fixed: false })]);
    renderWithQuery(<BekleyenKayitlarPage />);
    expect(await screen.findByText("Bu dosyadaki 27 satırın para birimi nedir?")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bu para birimini onayla" })).toBeDisabled();
  });

  it("gives a file that mentions two currencies no one-click answer and keeps its rows listed", async () => {
    listCurrencyQuestions.mockResolvedValue([question({ answerable: false, mentioned: ["TRY", "USD"], suggested: null, fixed: false })]);
    renderWithQuery(<BekleyenKayitlarPage />);
    expect(await screen.findByText(/birden çok para birimi anıyor \(TRY, USD\)/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Evet/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Olduğu gibi kabul et" })).toBeInTheDocument();
  });

  it("never promises that confirming the company currency releases rows it does not release", () => {
    expect(tr.heldRows.currencyBody).toMatch(/başka bir para birimi anmayan/);
    expect(JSON.stringify(tr)).not.toMatch(/şirketinizin para birimini onaylarsanız bu satırlar serbest kalır/);
  });
});
