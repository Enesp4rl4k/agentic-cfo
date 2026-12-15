/**
 * Every place a receivable's customer name is shown links to the card; a payable's counterparty does not, and a row
 * with no name has nothing to link.
 */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { ItemList } from "@/components/bu-hafta/ItemList";
import { CustomerLink } from "@/components/musteri/CustomerLink";
import type { ItemRow } from "@/lib/bu-hafta";

// useI18n reads the organisation locale: mocked, so no real client is reached.
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

const row = (id: string, who: string | null): ItemRow => ({
  id, who, description: "Fatura", amountCents: 100_00, date: "2026-12-16", overdue: false, daysLate: null, dueDate: "2026-12-16",
  item: { id, counterparty: who, description: "Fatura", amount_cents: 100_00, due_date: "2026-12-16", expected_date: "2026-12-16", delay_days: 0, is_overdue: false, instrument: "invoice", rescheduled: false, basis: "known", basis_reason: "document_due_date", basis_inputs: {} },
} as unknown as ItemRow);

describe("customer links", () => {
  it("links a receivable's name to the card by the item id", () => {
    render(<ItemList rows={[row("o1", "Mavi AŞ")]} fmt={(v) => String(v)} locale="tr-TR" customerLinks />);
    expect(screen.getByRole("link", { name: "Mavi AŞ" })).toHaveAttribute("href", "/musteriler/o1");
  });

  it("does not link a payable's counterparty or a row without a name", () => {
    render(<ItemList rows={[row("p1", "Tedarikçi AŞ"), row("o2", null)]} fmt={(v) => String(v)} locale="tr-TR" />);
    expect(screen.queryByRole("link")).toBeNull();
    render(<ItemList rows={[row("o3", null)]} fmt={(v) => String(v)} locale="tr-TR" customerLinks />);
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("encodes the key", () => {
    render(<CustomerLink itemId="a/b" name="X" />);
    expect(screen.getByRole("link", { name: "X" })).toHaveAttribute("href", "/musteriler/a%2Fb");
  });
});
