/**
 * Rows the system would not book alone: the person sees where each came from and why it waits,
 * accepts it as it is, corrects what was the problem, or rejects it. Unknown confidence is never a number.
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
import { HeldRowsLink } from "@/components/held-rows/HeldRowsLink";

const { listHeldRows, releaseHeldRows, rejectHeldRows, getBaseCurrency, confirmBaseCurrency } = heldRowsSpies;

beforeEach(() => {
  for (const fn of [listHeldRows, releaseHeldRows, rejectHeldRows, getBaseCurrency, confirmBaseCurrency]) fn.mockClear();
  listHeldRows.mockResolvedValue([heldRowFixture, heldNoCurrencyFixture]);
  getBaseCurrency.mockResolvedValue({ currency: null, confirmed: false, waiting_for_currency: 1 });
});

describe("İncelemenizi bekleyen kayıtlar", () => {
  it("shows the source document and the reason in plain Turkish, never a percentage for an unscored row", async () => {
    renderWithQuery(<BekleyenKayitlarPage />);
    expect(await screen.findByText("Elektrik faturası")).toBeInTheDocument();
    expect(screen.getAllByText(/mart\.csv/).length).toBe(2);
    expect(screen.getByText("güven bilinmiyor")).toBeInTheDocument();
    expect(screen.getByText("para birimi bilinmiyor")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/%\s?\d/);
  });

  it("writes a held amount with its kuruş, never rounded to whole lira", async () => {
    listHeldRows.mockResolvedValue([
      { ...heldRowFixture, id: "k1", amount_cents: 6_150_050, description: "Kuruşlu bir" },
      { ...heldRowFixture, id: "k2", amount_cents: 3_840_075, description: "Kuruşlu iki" },
      { ...heldRowFixture, id: "k3", amount_cents: 1_500_000, description: "Tam lira" },
    ]);
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Kuruşlu bir");
    const text = document.body.textContent ?? "";
    expect(text).toContain("61.500,50");
    expect(text).toContain("38.400,75");
    expect(text).toContain("15.000");
    expect(text).not.toMatch(/61\.501|38\.401/);
  });

  it("accepts a row as it is, and refuses to when something is missing", async () => {
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Elektrik faturası");
    const accept = screen.getAllByRole("button", { name: "Olduğu gibi kabul et" });
    expect(accept[1]).toBeDisabled(); // no currency: needs a correction first
    await user.click(accept[0]);
    await waitFor(() => expect(releaseHeldRows).toHaveBeenCalledWith({ ids: ["h1"] }));
  });

  it("corrects the missing currency and accepts, sending only what was fixed", async () => {
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Kira");
    await user.click(screen.getByRole("button", { name: "Düzelt ve kabul et" }));
    const fields = screen.getAllByLabelText("Para birimi");
    await user.type(fields[fields.length - 1], "TRY");
    await user.click(screen.getAllByRole("button", { name: "Düzelt ve kabul et" })[0]);
    await waitFor(() =>
      expect(releaseHeldRows).toHaveBeenCalledWith({ ids: ["h2"], corrections: { h2: { currency: "TRY" } } }),
    );
  });

  it("takes a missing amount in lira as it is written, says so beside the box, and sends kuruş", async () => {
    const user = userEvent.setup();
    listHeldRows.mockResolvedValue([{ ...heldRowFixture, id: "a1", amount_cents: null, description: "Tutarsız satır", reasons: ["amount_missing"] }]);
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Tutarsız satır");
    await user.click(screen.getByRole("button", { name: "Düzelt ve kabul et" }));
    // a visible label with the unit: nobody is asked for kuruş in a box that does not say so
    const box = screen.getByLabelText("Tutar (TL)");
    expect(screen.getByText("Tutar (TL)")).toBeVisible();
    expect(box).toHaveAttribute("type", "text");
    expect(document.body.textContent).not.toMatch(/kuruş\)/);
    await user.type(box, "1.500,50");
    await user.click(screen.getAllByRole("button", { name: "Düzelt ve kabul et" })[0]);
    await waitFor(() =>
      expect(releaseHeldRows).toHaveBeenCalledWith({ ids: ["a1"], corrections: { a1: { amount_cents: 150_050 } } }),
    );
  });

  it("books 1.500 TL as 1.500 TL: a whole-lira amount typed plainly is not read as kuruş", async () => {
    const user = userEvent.setup();
    listHeldRows.mockResolvedValue([{ ...heldRowFixture, id: "a1", amount_cents: null, description: "Tutarsız satır", reasons: ["amount_missing"] }]);
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Tutarsız satır");
    await user.click(screen.getByRole("button", { name: "Düzelt ve kabul et" }));
    await user.type(screen.getByLabelText("Tutar (TL)"), "1500");
    await user.click(screen.getAllByRole("button", { name: "Düzelt ve kabul et" })[0]);
    await waitFor(() =>
      expect(releaseHeldRows).toHaveBeenCalledWith({ ids: ["a1"], corrections: { a1: { amount_cents: 150_000 } } }),
    );
  });

  it("does not send an amount it cannot read as written, and says how to write it", async () => {
    const user = userEvent.setup();
    listHeldRows.mockResolvedValue([{ ...heldRowFixture, id: "a1", amount_cents: null, currency: "USD", description: "Tutarsız satır", reasons: ["amount_missing"] }]);
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Tutarsız satır");
    await user.click(screen.getByRole("button", { name: "Düzelt ve kabul et" }));
    const box = screen.getByLabelText("Tutar (USD)"); // the row's own currency, never "TL" on a dollar row
    for (const bad of ["1500.50", "abc"]) {
      await user.clear(box);
      await user.type(box, bad);
      await user.click(screen.getAllByRole("button", { name: "Düzelt ve kabul et" })[0]);
      expect(await screen.findByText(/Tutarı 1\.500,50 biçiminde yazın/)).toHaveAttribute("role", "alert");
      expect(box).toHaveAttribute("aria-invalid", "true");
    }
    // left empty is not an amount either
    await user.clear(box);
    await user.click(screen.getAllByRole("button", { name: "Düzelt ve kabul et" })[0]);
    expect(await screen.findByText(/Kayıt gönderilmedi\./)).toBeInTheDocument();
    expect(releaseHeldRows).not.toHaveBeenCalled();
  });

  it("answers the opening-balance question in its own words, with the same effect as before", async () => {
    const user = userEvent.setup();
    listHeldRows.mockResolvedValue([
      { ...heldRowFixture, id: "o1", description: "Devir", reasons: ["opening_or_deposit"] },
      { ...heldRowFixture, id: "o2", description: "Devir 2", reasons: ["opening_or_withdrawal"] },
    ]);
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Devir");
    expect(screen.queryByRole("button", { name: "Olduğu gibi kabul et" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reddet" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Gerçek giriş" }));           // a real movement: counts (release)
    await waitFor(() => expect(releaseHeldRows).toHaveBeenCalledWith({ ids: ["o1"] }));
    await user.click(screen.getAllByRole("button", { name: "Devir bakiyesi (hareket değil)" })[1]);   // an opening balance: counts for nothing (reject)
    await waitFor(() => expect(rejectHeldRows).toHaveBeenCalledWith({ ids: ["o2"] }));
    expect(screen.getByRole("button", { name: "Gerçek çıkış" })).toBeInTheDocument();
  });

  it("says in a few words why a carried-balance or total row waits, and asks a total row with two clear answers", async () => {
    const user = userEvent.setup();
    listHeldRows.mockResolvedValue([
      { ...heldRowFixture, id: "t1", description: "Aylık Gelen Özeti", reasons: ["summary_suspect"], summary_evidence: { code: "same_direction", count: 4 } },
      { ...heldRowFixture, id: "t2", description: "Genel Yekûn", reasons: ["summary_suspect"], summary_evidence: { code: "name", count: 0 } },
      { ...heldRowFixture, id: "t3", description: "Devreden Bakiye", reasons: ["opening_or_deposit"] },
    ]);
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Aylık Gelen Özeti");
    expect(screen.getAllByText("Toplam satırı gibi görünüyor")).toHaveLength(2);
    expect(screen.getByText("Tutarı, aynı yöndeki diğer 4 satırın toplamına eşit.")).toBeInTheDocument();
    expect(screen.getByText("Adı bir toplam ya da özet satırının adı.")).toBeInTheDocument();
    expect(screen.getByText("Devir satırı gibi görünüyor")).toBeInTheDocument();
    expect(screen.getByText("Bu satır dönem başı devir bakiyesi mi, yoksa gerçek bir giriş mi?")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Olduğu gibi kabul et" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reddet" })).not.toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "Toplam satırı (hareket değil)" })[0]);
    await waitFor(() => expect(rejectHeldRows).toHaveBeenCalledWith({ ids: ["t1"] }));
    await user.click(screen.getAllByRole("button", { name: "Gerçek hareket" })[1]);
    await waitFor(() => expect(releaseHeldRows).toHaveBeenCalledWith({ ids: ["t2"] }));
  });

  it("rejects a row", async () => {
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Elektrik faturası");
    await user.click(screen.getAllByRole("button", { name: "Reddet" })[0]);
    await waitFor(() => expect(rejectHeldRows).toHaveBeenCalledWith({ ids: ["h1"] }));
  });

  it("asks for the company currency with a list and no value chosen, and confirms what the person picks", async () => {
    const user = userEvent.setup();
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Şirketinizin para birimi");
    const secim = screen.getByLabelText("Para birimi") as HTMLSelectElement;
    expect(secim.value).toBe("");
    expect(screen.getByRole("button", { name: "Para birimini onayla" })).toBeDisabled();
    await user.selectOptions(secim, "TRY");
    await user.click(screen.getByRole("button", { name: "Para birimini onayla" }));
    await waitFor(() => expect(confirmBaseCurrency).toHaveBeenCalledWith("TRY", false));
  });

  it("says when nothing waits", async () => {
    listHeldRows.mockResolvedValue([]);
    renderWithQuery(<BekleyenKayitlarPage />);
    expect(await screen.findByText("İncelemenizi bekleyen kayıt yok.")).toBeInTheDocument();
  });
});

describe("the link from the upload, the radar and the approvals page", () => {
  it("says how many rows wait and links to the list", async () => {
    renderWithQuery(<HeldRowsLink />);
    const link = await screen.findByRole("link", { name: "2 kayıt incelemenizi bekliyor" });
    expect(link).toHaveAttribute("href", "/bekleyen-kayitlar");
  });

  it("carries the job when it is the result of one upload", async () => {
    renderWithQuery(<HeldRowsLink jobId="j1" />);
    const link = await screen.findByRole("link", { name: "Bu yüklemeden 2 kayıt incelemenizi bekliyor" });
    expect(link).toHaveAttribute("href", "/bekleyen-kayitlar?job=j1");
  });

  it("says that the figures are incomplete where it stands beside figures", async () => {
    renderWithQuery(<HeldRowsLink jobId="j1" incomplete />);
    expect(await screen.findByRole("note")).toHaveTextContent(
      "Buradaki rakamlar eksik: yanıtınızı bekleyen kayıtlar hiçbir toplama dahil değil.",
    );
    expect(screen.getByRole("link", { name: "Bu yüklemeden 2 kayıt incelemenizi bekliyor" })).toHaveAttribute("href", "/bekleyen-kayitlar?job=j1");
  });

  it("says nothing about incomplete figures when no row waits", async () => {
    listHeldRows.mockResolvedValue([]);
    const { container } = renderWithQuery(<HeldRowsLink incomplete />);
    await waitFor(() => expect(listHeldRows).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing when no row waits", async () => {
    listHeldRows.mockResolvedValue([]);
    const { container } = renderWithQuery(<HeldRowsLink />);
    await waitFor(() => expect(listHeldRows).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});
