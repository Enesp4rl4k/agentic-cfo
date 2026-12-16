/**
 * The two pages: /musteriler (the list) and /musteriler/[key] (the card, opened with a customer key or any open item
 * id of the customer). Every API module the pages' components call is mocked, so nothing reaches a real client.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";
import { cardFixture, listRowFixture } from "./helpers/customer-fixtures";

const getCustomers = vi.fn();
const getCustomerCard = vi.fn();
const getReceivableChases = vi.fn();
const params = { key: "o1" };

// The radar is read for held open invoices (never "no customer" while an answer is pending): mocked like every API module.
vi.mock("@/lib/api/ledger", () => ({ getCashRadar: () => Promise.resolve({ currency: "TRY", held_open_invoices: null, ledger_update: null }) }));
vi.mock("next/navigation", () => ({ useParams: () => params, useRouter: () => ({ push: vi.fn(), replace: vi.fn() }), usePathname: () => "/musteriler" }));
vi.mock("@/lib/api/customers", () => ({
  getCustomers: (...a: unknown[]) => getCustomers(...a),
  getCustomerCard: (...a: unknown[]) => getCustomerCard(...a),
  saveCustomerContact: vi.fn(),
  deleteCustomerContact: vi.fn(),
  linkCustomers: vi.fn(),
  unlinkCustomers: vi.fn(),
}));
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: (...a: unknown[]) => getReceivableChases(...a),
  markReceivableChased: vi.fn(),
  undoReceivableChase: vi.fn(),
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import CustomersPage from "@/app/(dashboard)/musteriler/page";
import CustomerCardPage from "@/app/(dashboard)/musteriler/[key]/page";

beforeEach(() => {
  getCustomers.mockReset().mockResolvedValue({ customers: [listRowFixture("Mavi AŞ", "n3")], truncated: false });
  getCustomerCard.mockReset().mockResolvedValue(cardFixture());
  getReceivableChases.mockReset().mockResolvedValue({ can_mark: true, marks: [], customer_delays: [] });
  params.key = "o1";
});

describe("the pages", () => {
  it("the list page shows the customers", async () => {
    renderWithQuery(<CustomersPage />);
    expect(await screen.findByRole("heading", { name: "Müşteriler" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /Mavi AŞ/ })).toHaveAttribute("href", "/musteriler/n3");
  });

  it("the card page asks for the customer named in the address, whether a key or an item id", async () => {
    renderWithQuery(<CustomerCardPage />);
    expect(await screen.findByRole("heading", { name: "Mavi Tekstil A.Ş." })).toBeInTheDocument();
    expect(getCustomerCard).toHaveBeenCalledWith("o1");
    expect(screen.getByRole("link", { name: "Müşteriler listesine dön" })).toHaveAttribute("href", "/musteriler");
  });
});
