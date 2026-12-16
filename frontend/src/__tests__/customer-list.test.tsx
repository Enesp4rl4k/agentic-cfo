/**
 * "Müşteriler": one line per customer with facts only. Searching folds Turkish letters, sorting uses the facts shown
 * (nothing recorded sorts last), amounts stay per currency, and there is no score column.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQuery } from "./dashboard-mocks";
import { listRowFixture } from "./helpers/customer-fixtures";

const getCustomers = vi.fn();
const getReceivableChases = vi.fn();

// The radar is read for held open invoices (never "no customer" while an answer is pending): mocked like every API module.
vi.mock("@/lib/api/ledger", () => ({ getCashRadar: () => Promise.resolve({ currency: "TRY", held_open_invoices: null, ledger_update: null }) }));
vi.mock("@/lib/api/customers", () => ({ getCustomers: (...a: unknown[]) => getCustomers(...a), getCustomerCard: vi.fn() }));
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: (...a: unknown[]) => getReceivableChases(...a),
  markReceivableChased: vi.fn(),
  undoReceivableChase: vi.fn(),
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { CustomerList } from "@/components/musteri/CustomerList";
import { sortRows } from "@/components/musteri/sort";

const rows = [
  listRowFixture("Işık Gıda", "n1", { oldest_overdue_days: 5, last_reminder_prepared: "2026-12-01" }),
  listRowFixture("İpek Tekstil", "n2", { oldest_overdue_days: 40, last_promise: { promised_on: "2026-12-20", recorded_on: "2026-12-10" } }),
  listRowFixture("Mavi AŞ", "n3", {
    oldest_overdue_days: null, open_totals: [{ currency: "TRY", count: 1, amount_cents: 120_000 }, { currency: "USD", count: 1, amount_cents: 5_000 }],
    open_count: 2, spelling_count: 2, contact_held: true,
  }),
  listRowFixture("Yeşil Ltd.", "n4", { open_count: 0, open_totals: [], oldest_overdue_days: null }),
];

beforeEach(() => {
  getCustomers.mockReset().mockResolvedValue({ customers: rows, truncated: false });
  getReceivableChases.mockReset().mockResolvedValue({ can_mark: true, marks: [], customer_delays: [] });
});

const names = () => screen.getAllByTestId("customer-row").map((r) => within(r).getAllByRole("link")[0]?.textContent);

describe("the list", () => {
  it("shows the facts per customer, amounts per currency, and no score column", async () => {
    renderWithQuery(<CustomerList />);
    await screen.findByTestId("customers-table");
    const headers = screen.getAllByRole("columnheader", { hidden: true }).map((h) => h.textContent);
    expect(headers).toEqual(["Müşteri", "Açık alacak", "En eski gecikme", "Son söz", "Son hazırlanan hatırlatma"]);
    const mavi = screen.getAllByTestId("customer-row")[2] as HTMLElement;
    expect(mavi).toHaveTextContent("₺1.200,00");
    expect(mavi).toHaveTextContent("$50,00");
    expect(mavi).toHaveTextContent("2 yazım birleşik");
    expect(mavi).toHaveTextContent("İletişim bilgisi kayıtlı");
    expect(within(mavi).getByRole("link", { name: /Mavi AŞ/ })).toHaveAttribute("href", "/musteriler/n3");
    const ipek = screen.getAllByTestId("customer-row")[1] as HTMLElement;
    expect(ipek).toHaveTextContent("40 gün");
    expect(ipek).toHaveTextContent("20 Aralık 2026 için söz · kaydedilen: 10 Aralık 2026");
    expect(screen.getAllByTestId("customer-row")[3]).toHaveTextContent("Açık alacak yok");
    expect(screen.queryByText(/skor|risk|kötü|güvenilir/i)).toBeNull();
  });

  it("searches by name with Turkish letters folded", async () => {
    renderWithQuery(<CustomerList />);
    await screen.findByTestId("customers-table");
    await userEvent.type(screen.getByLabelText("Müşteri adı ara"), "ışık");
    expect(names()).toEqual(["Işık Gıda"]);
    await userEvent.clear(screen.getByLabelText("Müşteri adı ara"));
    await userEvent.type(screen.getByLabelText("Müşteri adı ara"), "IPEK");
    expect(names()).toEqual(["İpek Tekstil"]);
    await userEvent.clear(screen.getByLabelText("Müşteri adı ara"));
    await userEvent.type(screen.getByLabelText("Müşteri adı ara"), "yok böyle");
    expect(await screen.findByText("Aramanızla eşleşen müşteri yok.")).toBeInTheDocument();
  });

  it("sorts by a fact shown and puts customers with nothing recorded last, in either direction", async () => {
    renderWithQuery(<CustomerList />);
    await screen.findByTestId("customers-table");
    await userEvent.selectOptions(screen.getByLabelText("Sırala"), "overdue");
    expect(names()).toEqual(["Işık Gıda", "İpek Tekstil", "Mavi AŞ", "Yeşil Ltd."]);
    await userEvent.click(screen.getByRole("button", { name: "Artan sıra" }));
    expect(names()).toEqual(["İpek Tekstil", "Işık Gıda", "Mavi AŞ", "Yeşil Ltd."]);
    expect(screen.getByText(/tutara göre sıralama yoktur/)).toBeInTheDocument();
  });

  it("orders pure data without a score, nulls last", () => {
    const sorted = sortRows(rows, "reminder", true).map((r) => r.key);
    expect(sorted).toEqual(["n1", "n2", "n3", "n4"]);
    expect(sortRows(rows, "promise", false).map((r) => r.key)[0]).toBe("n2");
  });

  it("says so when no receivable names a customer", async () => {
    getCustomers.mockResolvedValue({ customers: [], truncated: false });
    renderWithQuery(<CustomerList />);
    expect(await screen.findByText("Kayıtlarda müşteri adı olan alacak yok.")).toBeInTheDocument();
  });

  it("says when only part of the records was read", async () => {
    getCustomers.mockResolvedValue({ customers: rows, truncated: true });
    renderWithQuery(<CustomerList />);
    expect(await screen.findByText(/yalnızca bir kısmı okundu/)).toBeInTheDocument();
  });

  it("tells a role that may not read customers so, without asking the server for the list", async () => {
    getReceivableChases.mockResolvedValue({ can_mark: false, marks: [], customer_delays: [] });
    renderWithQuery(<CustomerList />);
    expect(await screen.findByTestId("no-permission")).toBeInTheDocument();
    expect(getCustomers).not.toHaveBeenCalled();
  });

  it("offers a retry when loading fails", async () => {
    getCustomers.mockRejectedValueOnce(new Error("x")).mockResolvedValue({ customers: rows, truncated: false });
    renderWithQuery(<CustomerList />);
    await userEvent.click(await screen.findByRole("button", { name: "Yeniden dene" }));
    expect(await screen.findByTestId("customers-table")).toBeInTheDocument();
  });
});
