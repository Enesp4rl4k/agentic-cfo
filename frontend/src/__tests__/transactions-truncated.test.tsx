/**
 * The transactions page asks for one page of rows (2000). A job with more used to show "Toplam giriş / çıkış / net"
 * added up from the rows that arrived, under a count of 2000, with nothing saying rows were missing: a wrong figure
 * that read as the job's total. The backend now sends the totals of EVERY row (`totals`) and the page uses them; when
 * the list is not the whole job it says so, with both numbers.
 */
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { dataBox } = vi.hoisted(() => ({ dataBox: { current: null as Record<string, unknown> | null } }));

vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "o", name: "T", locale: "tr-TR", base_currency: "TRY", base_currency_confirmed: true, effective_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, locale: "tr-TR",
  }),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=job-1") }));
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({ data: [], isLoading: false }),
  useTransactions: () => ({ data: dataBox.current, isLoading: false, error: null }),
  useCorrectCategory: () => ({ mutate: vi.fn(), isPending: false }),
}));

import TransactionsPage from "@/app/(dashboard)/transactions/page";

const tx = (id: string, cents: number, currency: string, type = "income") => ({
  id, job_id: "job-1", amount_cents: cents, currency, type, category: type === "income" ? "revenue" : "other_expense",
  description: `d-${id}`, vendor: null, transaction_date: "2026-01-10T00:00:00+00:00", confidence: 0.9,
});
const base = { state: "confirmed", currency: "TRY", confirmed: true, dominant: null, present: { TRY: 4, USD: 1 }, confirm_path: "/bekleyen-kayitlar" };
const wrap = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><TransactionsPage /></QueryClientProvider>);
};
const strip = (label: string) => screen.getByText(label).parentElement?.textContent ?? "";

afterEach(() => vi.clearAllMocks());

describe("transactions page: a job larger than the page", () => {
  // 3000 rows in the job, 2 of them on the page. In: 90.000 TL over the job, 10.000 TL on the page.
  const cut = {
    total: 3000, limit: 2000, offset: 0, base, truncated: true,
    totals: [
      { currency: "TRY", cash_in_cents: 9_000_000, cash_out_cents: 2_500_000, rows: 2990 },
      { currency: "USD", cash_in_cents: 700_000, cash_out_cents: 0, rows: 10 },
    ],
    transactions: [tx("a", 1_000_000, "TRY"), tx("b", 300_000, "TRY", "expense")],
  };

  it("shows the totals of the whole job, not of the rows that arrived", () => {
    dataBox.current = cut;
    wrap();
    expect(strip("Toplam giriş")).toMatch(/90\.000/);
    expect(strip("Toplam çıkış")).toMatch(/25\.000/);
    expect(strip("Net")).toMatch(/65\.000/);
    expect(strip("Toplam giriş")).not.toMatch(/10\.000/);
    // the other currency's line comes from the whole job too, though no USD row is on the page
    expect(screen.getByTestId("other-currency-lines").textContent).toMatch(/7\.000/);
  });

  it("says the list is not the whole job, with both numbers", () => {
    dataBox.current = cut;
    wrap();
    const note = screen.getByTestId("transactions-truncated");
    expect(note.textContent).toContain("3000");
    expect(note.textContent).toContain("2");
    expect(note.textContent).toMatch(/toplamlar .*tüm/i);
    expect(screen.getByText(/^3000 işlem ·/)).toBeTruthy();    // the header counts the job, not the page
  });

  it("says nothing when the page holds every row", () => {
    dataBox.current = {
      total: 2, limit: 2000, offset: 0, base: { ...base, present: { TRY: 2 } }, truncated: false,
      totals: [{ currency: "TRY", cash_in_cents: 1_000_000, cash_out_cents: 300_000, rows: 2 }],
      transactions: cut.transactions,
    };
    wrap();
    expect(screen.queryByTestId("transactions-truncated")).toBeNull();
    expect(strip("Toplam giriş")).toMatch(/10\.000/);
    expect(strip("Net")).toMatch(/7\.000/);
  });

  it("an older backend without `totals`: the rows are added up as before, and a short list is still said", () => {
    dataBox.current = { total: 3000, limit: 2000, offset: 0, base, transactions: cut.transactions };
    wrap();
    expect(strip("Toplam giriş")).toMatch(/10\.000/);
    const note = screen.getByTestId("transactions-truncated");
    expect(note.textContent).toMatch(/toplamlar .*yalnızca/i);  // the figures above are of the listed rows only
  });
});
