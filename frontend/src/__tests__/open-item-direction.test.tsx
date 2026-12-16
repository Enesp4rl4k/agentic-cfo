/**
 * A list of open invoices whose Borç/Alacak words do not say whose books they are written from is asked in the
 * owner's own words (is this owed to you, or do you have to pay it?), with one real row of the file, and nothing of a
 * bank statement: no "money out of your account", no raw column list, no account to remember it for.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { fileQuestionFixture, heldRowFixture, heldRowsSpies, renderWithQuery } from "./dashboard-mocks";

vi.mock("@/lib/api/heldRows", async () => (await import("./dashboard-mocks")).heldRowsModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("") }));
vi.mock("@/lib/api/decisionRecords", () => ({ listDecisionEntries: async () => ({ entries: [], total: 0 }) }));
vi.mock("next-auth/react", () => ({ useSession: () => ({ status: "authenticated", data: { user: { role: "owner" } } }) }));

import BekleyenKayitlarPage from "@/app/(dashboard)/bekleyen-kayitlar/page";

const { listHeldRows, listFileQuestions, answerFileDirection, listDirectionMappings, getBaseCurrency } = heldRowsSpies;

const fileRow = { ...heldRowFixture, id: "f1", description: "Yıldız Gıda Ltd EV100", type: null, direction_file: "f9", reasons: ["direction_file_unknown"] };

/** The v02 layout: separate Borç and Alacak columns, no total column that proves whose books they are. */
const splitColumns = {
  ...fileQuestionFixture,
  reason: "convention_unverified",
  identity: false,
  rows: 6,
  options: ["as_read", "inverted", "mixed"],
  question: {
    columns: [
      { name: "tarih", role: "date" },
      { name: "açıklama", role: "description" },
      { name: "borç", role: "debit" },
      { name: "alacak", role: "credit" },
      { name: "fatura no", role: null },
    ],
    samples: [
      { date: "2026-10-03", description: "Yıldız Gıda Ltd EV100", debit: "12000", credit: "" },
      { date: "2026-10-09", description: "Kaya Tekstil AŞ EV101", debit: "", credit: "15137.41" },
    ],
    mapping: [
      { label: "borç", means: "expense" },
      { label: "alacak", means: "income" },
    ],
    document_kind: "open_items",
  },
};

/** The rapor_duzeni_1 layout: one amount column and a type column that says "alacak"/"borç". */
const typeColumn = {
  ...splitColumns,
  question: {
    columns: [
      { name: "tarih", role: "date" },
      { name: "açıklama", role: "description" },
      { name: "tutar", role: "amount" },
      { name: "tip", role: "direction" },
    ],
    samples: [{ date: "2026-10-05", description: "Yıldız Gıda Ltd FTR20261000", amount: "34554.29", direction: "alacak" }],
    mapping: [{ label: "alacak", means: "income" }],
    document_kind: "open_items",
  },
};

beforeEach(() => {
  for (const fn of [listHeldRows, listFileQuestions, answerFileDirection, listDirectionMappings]) fn.mockClear();
  listHeldRows.mockResolvedValue([fileRow]);
  listDirectionMappings.mockResolvedValue([]);
  getBaseCurrency.mockResolvedValue({ currency: "TRY", confirmed: true, waiting_for_currency: 0 });
});

describe("Açık fatura listesinin yön sorusu", () => {
  it("asks in the owner's words with one example row from the file, and says nothing of a bank account", async () => {
    listFileQuestions.mockResolvedValue({ files: [splitColumns], canRemember: true });
    renderWithQuery(<BekleyenKayitlarPage />);
    expect(await screen.findByText("Bu açık fatura listesinde kim kime ödeyecek?")).toBeInTheDocument();
    expect(
      screen.getByText('Bu listedeki "Alacak" sütunu size ödenecek tutar mı, sizin ödeyeceğiniz tutar mı?'),
    ).toBeInTheDocument();
    expect(screen.getByText('Dosyadan bir örnek: Yıldız Gıda Ltd EV100, "Borç" sütununda 12.000,00')).toBeInTheDocument();
    expect(screen.getByText(/sistem tahmin etmez/)).toBeInTheDocument();
    const text = screen.getByTestId("open-item-direction").textContent ?? "";
    for (const bank of ["ÇIKAN", "banka", "ekstre", "hesabınızdan", "Algılanan sütunlar", "Örnek satırlar", "hatırla"]) {
      expect(text).not.toContain(bank);
    }
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.getByText("Cevabınız yalnızca bu dosya için geçerli olur; bir sonraki listede yine sorulur.")).toBeInTheDocument();
  });

  it("names what each choice means, and sends the answer without remembering it", async () => {
    const user = userEvent.setup();
    listFileQuestions.mockResolvedValue({ files: [splitColumns], canRemember: true });
    renderWithQuery(<BekleyenKayitlarPage />);
    const asRead = await screen.findByRole("button", { name: '"Alacak" bana ödenecek, "Borç" benim ödeyeceğim tutar' });
    expect(screen.getByRole("button", { name: '"Alacak" benim ödeyeceğim, "Borç" bana ödenecek tutar' })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Satırları tek tek düzelteceğim" })).toBeInTheDocument();
    await user.click(asRead);
    await waitFor(() =>
      expect(answerFileDirection).toHaveBeenCalledWith({ job_id: "j9", file_key: "f9", answer: "as_read", remember: false }),
    );
  });

  it("reads a type column's word as the question when the file has no Borç/Alacak columns", async () => {
    listFileQuestions.mockResolvedValue({ files: [typeColumn], canRemember: true });
    renderWithQuery(<BekleyenKayitlarPage />);
    expect(
      await screen.findByText('Bu listede "Alacak" yazan satırlar size ödenecek tutar mı, sizin ödeyeceğiniz tutar mı?'),
    ).toBeInTheDocument();
    expect(screen.getByText('Dosyadan bir örnek: Yıldız Gıda Ltd FTR20261000, 34.554,29, "Alacak" yazıyor')).toBeInTheDocument();
    expect(screen.getByRole("button", { name: '"Alacak" bana ödenecek tutar' })).toBeInTheDocument();
  });

  it("asks whether the whole list is owed to you or owed by you when the file has no direction at all", async () => {
    const user = userEvent.setup();
    const none = { ...splitColumns, reason: "no_signal", options: ["mixed", "only_expense", "only_income"] };
    listFileQuestions.mockResolvedValue({ files: [none], canRemember: true });
    renderWithQuery(<BekleyenKayitlarPage />);
    expect(
      await screen.findByText("Bu listedeki tutarların hepsi size ödenecek tutar mı, hepsi sizin ödeyeceğiniz tutar mı?"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Hepsi benim ödeyeceğim" }));
    await waitFor(() =>
      expect(answerFileDirection).toHaveBeenCalledWith({ job_id: "j9", file_key: "f9", answer: "only_expense", remember: false }),
    );
  });

  it("keeps a bank statement's own question for a statement", async () => {
    listFileQuestions.mockResolvedValue({
      files: [{ ...splitColumns, question: { ...splitColumns.question, document_kind: undefined } }],
      canRemember: true,
    });
    renderWithQuery(<BekleyenKayitlarPage />);
    expect(await screen.findByText("Bu ekstrede tutarlar hangi yönde?")).toBeInTheDocument();
    expect(screen.queryByTestId("open-item-direction")).toBeNull();
  });
});
