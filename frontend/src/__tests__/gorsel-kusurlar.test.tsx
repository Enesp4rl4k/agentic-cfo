/**
 * Visual-defect fixes: the decision log's outcome badges speak the user's language (unknown codes become a neutral phrase),
 * the /kararlar page sits in the same container as its sibling pages, and a radar row's reminder mark can
 * not push the amount off the first line.
 */
import React from "react";
import { readFileSync } from "node:fs";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DecisionList } from "@/components/decisions/DecisionList";
import { ItemList } from "@/components/bu-hafta/ItemList";
import type { DecisionEntry } from "@/lib/api/decisionRecords";
import type { ItemRow } from "@/lib/bu-hafta";
import { en } from "@/lib/i18n/messages/en";
import { tr } from "@/lib/i18n/messages/tr";
import { negate } from "@/lib/missing";

vi.mock("@/hooks/useI18n", () => ({ useI18n: () => ({ locale: "tr", t: tr }) }));
vi.mock("@/components/radar/basis", () => ({ BasisTag: () => null, formatDay: (d: string) => d }));

const entry = (outcome: string): DecisionEntry => ({
  id: `d-${outcome}`, kind: "member_change", target_type: "member", target_id: "m1", outcome,
  decided_by: null, decided_via: "system", rule_id: null, decided_at: "2024-02-16T10:00:00Z", reason: null,
  evidence_refs: [], before: null, after: null, supersedes_id: null, superseded_by_id: null,
});

describe("decision outcome badges", () => {
  const codes: [string, string][] = [
    ["joined", "Katıldı"], ["invited", "Davet edildi"], ["reported_done", "Yapıldı olarak bildirildi"],
    ["entered", "Kaydedildi"], ["chased", "Arandı"],
  ];
  it.each(codes)("shows %s as a Turkish label, not the raw code", (code, label) => {
    render(<DecisionList entries={[entry(code)]} />);
    expect(screen.getByText(label)).toBeTruthy();
    expect(screen.queryByText(code)).toBeNull();
  });

  it("says an unknown code in a neutral phrase, never as the code", () => {
    render(<DecisionList entries={[entry("brand_new_code")]} />);
    expect(screen.getByText("Kayda geçti")).toBeTruthy();
    expect(screen.queryByText("brand_new_code")).toBeNull();
  });

  it("has every outcome label in both languages", () => {
    expect(Object.keys(en.decisionLog.outcomes).sort()).toEqual(Object.keys(tr.decisionLog.outcomes).sort());
    for (const [, label] of codes) expect(Object.values(tr.decisionLog.outcomes)).toContain(label);
  });
});

describe("/kararlar page container", () => {
  it("uses the same centred, padded container as the sibling pages", () => {
    const src = readFileSync("src/app/(dashboard)/kararlar/page.tsx", "utf8");
    expect(src).toMatch(/className="mx-auto [^"]*max-w-\w+[^"]*p-4 sm:p-8"/);
  });
});

describe("radar row layout", () => {
  const row = { id: "r1", who: "Müşteri A", description: "", date: "2025-01-06", dueDate: null, daysLate: null, overdue: false, amountCents: 125000, item: {} } as unknown as ItemRow;
  it("puts the amount beside the name and the extra under both, spanning the row", () => {
    const { container } = render(
      <ItemList rows={[row]} locale="tr" fmt={(v) => `₺${v}`} extra={() => <button type="button">Aradım</button>} />,
    );
    const li = container.querySelector("li")!;
    expect(li.className).toContain("grid-cols-[minmax(0,1fr)_auto]");
    expect(li.className).not.toContain("flex-wrap");
    const [name, amount, extra] = Array.from(li.children);
    expect(name.textContent).toContain("Müşteri A");
    expect(amount.textContent).toBe("₺1250");
    expect(extra.className).toContain("col-span-2");
    expect(extra.textContent).toBe("Aradım");
  });
  it("renders no extra wrapper when there is no extra", () => {
    const { container } = render(<ItemList rows={[row]} locale="tr" fmt={(v) => `${v}`} />);
    expect(container.querySelectorAll("li > *").length).toBe(2);
  });
});

describe("zero costs", () => {
  it("negate keeps zero positive so it never prints as -0", () => {
    expect(Object.is(negate(0), 0)).toBe(true);
    expect(negate(5)).toBe(-5);
  });
});
