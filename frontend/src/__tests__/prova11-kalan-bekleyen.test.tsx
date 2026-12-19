/**
 * Prova 11, kalan bulgular (4): the question on "Bekleyen kayıtlar" comes before the company-currency card,
 * and a row's date is written in Turkish, never as 2026-12-02.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen } from "@testing-library/react";
import { heldRowFixture, heldRowsSpies, renderWithQuery } from "./dashboard-mocks";

vi.mock("@/lib/api/heldRows", async () => (await import("./dashboard-mocks")).heldRowsModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("") }));
vi.mock("next-auth/react", () => ({ useSession: () => ({ status: "authenticated", data: { user: { role: "owner" } } }) }));

import BekleyenKayitlarPage from "@/app/(dashboard)/bekleyen-kayitlar/page";

const { listHeldRows, getBaseCurrency } = heldRowsSpies;

beforeEach(() => {
  listHeldRows.mockResolvedValue([
    { ...heldRowFixture, id: "o1", description: "Devir sorusu satırı", reasons: ["opening_or_deposit"], transaction_date: "2026-12-02T00:00:00" },
  ]);
  getBaseCurrency.mockResolvedValue({ currency: null, confirmed: false, waiting_for_currency: 1 });
});

describe("bekleyen kayıtlar: soru önce, para birimi kartı sonra", () => {
  it("the held row's question is above the company-currency card", async () => {
    renderWithQuery(<BekleyenKayitlarPage />);
    const question = await screen.findByText("Devir sorusu satırı");
    const card = await screen.findByText("Şirketinizin para birimi");
    // DOCUMENT_POSITION_FOLLOWING: the card comes after the question in the page.
    expect(question.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("writes the row's date in Turkish, not as an ISO day", async () => {
    renderWithQuery(<BekleyenKayitlarPage />);
    await screen.findByText("Devir sorusu satırı");
    const text = document.body.textContent ?? "";
    expect(text).toContain("2 Aralık 2026");
    expect(text).not.toMatch(/\d{4}-\d{2}-\d{2}/);
  });
});
