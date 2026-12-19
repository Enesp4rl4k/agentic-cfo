/**
 * Prova 9: tek kalemle rahatlatıcı başlık yok (kira, maaş, vergi girilmedi); başlık en düşük haftayı doğru söyler.
 */
import React from "react";
import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { tr } from "@/lib/i18n/messages/tr";
import type { CashRadar } from "@/lib/api/ledger";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import { RadarAnswer } from "@/components/radar/RadarAnswer";

const copy = tr.cashRadar;
const fmt = (v: number) => `₺${Math.round(v).toLocaleString("tr-TR")}`;

function radar(over: Record<string, unknown> = {}): CashRadar {
  return {
    starting_cash_cents: 48_626_00, starting_cash_as_of: "2026-12-17", shortfall: null,
    opening_cash: { as_of: "2026-12-17", age_days: 2, stale: false, left_out: [], accounts: [{}] },
    inflow_scope: { none_recorded: false },
    verdict: { state: "clear", evidence: "partial", missing: ["rent", "payroll", "tax"] },
    ...over,
  } as unknown as CashRadar;
}
const headline = (r: CashRadar) => render(<RadarAnswer radar={r} copy={copy} fmt={fmt} locale="tr" />).container.textContent ?? "";

describe("başlık: tek kalem girilince rahatlatıcı söz yok", () => {
  it("names what is missing and does not say the cash does not go below zero", () => {
    const text = headline(radar());
    expect(text).toBe("Girilenlere göre kasa eksiye düşmüyor; kira, maaş ve vergi girilmedi.");
  });

  it("names only the categories still missing", () => {
    const text = headline(radar({ verdict: { state: "clear", evidence: "partial", missing: ["tax"] } }));
    expect(text).toContain("vergi girilmedi");
    expect(text).not.toContain("kira");
  });

  it("says the plain sentence only when rent, payroll and tax are all entered", () => {
    expect(headline(radar({ verdict: { state: "clear", evidence: "entered", missing: [] } }))).toBe(copy.answerClear);
  });

  it("a payload that says nothing about the evidence is never reassuring", () => {
    expect(headline(radar({ verdict: { state: "clear" } }))).not.toContain("eksiye düşmüyor.");
  });
});

describe("başlık: ilk eksi hafta ile en düşük hafta ayrı söylenir", () => {
  const gap = (extra: Record<string, unknown> = {}) => radar({
    verdict: { state: "gap" }, inflow_scope: { none_recorded: true },
    shortfall: { week: 7, week_start: "2027-01-30", week_end: "2027-02-05", shortfall_cents: 75_748_00, driver: "x", actions: [], ...extra },
  });

  it("week 7 is where it goes below zero; the lowest point is its own week", () => {
    const text = headline(gap({ lowest_week: 12 }));
    expect(text).toContain("7. haftada");
    expect(text).toMatch(/En düşük nokta 12\. haftanın sonunda: .*75\.748/);
    expect(text).not.toMatch(/7\. haftada \([^)]*\) en düşük/);
  });

  it("when the first gap week is the lowest one the sentence stays short", () => {
    const text = headline(gap({ lowest_week: 7 }));
    expect(text).toMatch(/En düşük nokta .*75\.748/);
    expect(text).not.toContain("haftanın sonunda");
  });
});
