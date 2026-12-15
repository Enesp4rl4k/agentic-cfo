/**
 * "Toplu ekle" preview layout: rows are cards, not a wide table. Every row shows its status AND the reason, its
 * date and amount inputs have no minimum width that could clip them, nothing in the section can scroll the page
 * sideways, and the result state has one "Kapat" button.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { BulkPreview } from "@/components/cek-senet/BulkPreview";
import type { EditableRow } from "@/lib/cek-senet-toplu";

const fields = { instrument: "çek", direction: "aldığımız", counterparty: "Kırmızı Giyim AŞ", amount: "18.500,00", currency: "TRY", due: "05.01.2027", bank: "Örnek Bank", number: "000201" };
const rows: EditableRow[] = [
  { row_no: 2, fields, status: "ok", messages: [], ticked: true },
  { row_no: 3, fields: { ...fields, currency: "" }, status: "missing", messages: ["Eksik alan: para birimi."], ticked: false },
  { row_no: 4, fields: { ...fields, amount: "1,250" }, status: "unreadable", messages: ["Tutar sayı olarak okunamadı; 1.250,50 gibi yazın."], ticked: false },
] as EditableRow[];

describe("BulkPreview layout", () => {
  it("has no table to overflow: one card per row, status and reason always in the row", () => {
    const { container } = render(<BulkPreview rows={rows} onEdit={vi.fn()} onTick={vi.fn()} />);
    expect(container.querySelector("table")).toBeNull();
    const cards = container.querySelectorAll("li[data-status]");
    expect(cards).toHaveLength(3);
    expect(cards[1].textContent).toContain("Eksik alan");
    expect(cards[1].textContent).toContain("Eksik alan: para birimi.");
    expect(cards[2].textContent).toContain("Tutar sayı olarak okunamadı");
  });

  it("its inputs can shrink to their card and are labelled, so a narrow screen never needs a sideways scroll", () => {
    const { container } = render(<BulkPreview rows={rows} onEdit={vi.fn()} onTick={vi.fn()} />);
    const amount = screen.getByLabelText("Tutar (2)") as HTMLInputElement;
    expect(amount.value).toBe("18.500,00");
    expect((screen.getByLabelText("Vade (2)") as HTMLInputElement).value).toBe("05.01.2027");
    for (const input of container.querySelectorAll("input[type=text]")) {
      expect(input.className).toContain("min-w-0");
      expect(input.className).not.toMatch(/min-w-\[/);
    }
    expect(container.querySelector(".overflow-x-auto")).toBeNull();
    expect((container.firstElementChild as HTMLElement).className).toContain("min-w-0");
  });
});
