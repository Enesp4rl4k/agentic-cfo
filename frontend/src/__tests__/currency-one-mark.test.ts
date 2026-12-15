/**
 * One currency mark per amount. "₺7.450 USD" came from writing the company's formatted amount (with its own
 * symbol) and then the row's currency code after it. An amount is formatted in the currency it is in, once.
 */
import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";
import { formatCurrency } from "@/lib/utils";
import { kindLabel, outcomeLabel } from "@/lib/decision-history";
import { tr } from "@/lib/i18n/messages/tr";

const SRC = path.resolve(__dirname, "..");

function sources(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const full = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === "__tests__" || e.name === "generated" ? [] : sources(full);
    return /\.(ts|tsx)$/.test(e.name) ? [full] : [];
  });
}

// `${fmt(x)} ${row.currency}`: a formatted amount with a currency code written after it.
const TWO_MARKS = /\$\{\s*\w*(?:fmt|format|money)\w*\([^}]*\)\s*\}\s*\$\{[^}]*currency[^}]*\}/i;

describe("an amount carries one currency mark", () => {
  it("is not written as a formatted amount followed by a currency code anywhere", () => {
    const hits = sources(SRC).filter((f) => TWO_MARKS.test(fs.readFileSync(f, "utf-8"))).map((f) => path.relative(SRC, f));
    expect(hits).toEqual([]);
  });

  it("formats a dollar amount with the dollar mark only, a lira amount with the lira mark only", () => {
    const usd = formatCurrency(7450, "USD", "tr-TR");
    expect(usd).not.toContain("₺");
    expect(usd).not.toMatch(/USD/);
    const lira = formatCurrency(7450, "TRY", "tr-TR");
    expect(lira).toContain("₺");
    expect(lira).not.toMatch(/TRY|USD/);
  });

  it("says an amount with no stated currency as such, never with a guessed mark", () => {
    expect(formatCurrency(7450, null, "tr-TR")).toBe("7.450");
    expect(formatCurrency(7450, "?", "tr-TR")).toContain("para birimi bilinmiyor");
  });
});

describe("a decision kind or outcome with no word is neutral, never the code", () => {
  it("falls back to a Turkish phrase", () => {
    expect(kindLabel(tr.decisionLog, "action_decision")).toBe(tr.decisionLog.kinds.action_decision);
    expect(kindLabel(tr.decisionLog, "brand_new_kind")).toBe("Diğer karar");
    expect(outcomeLabel(tr.decisionLog, "brand_new_code")).toBe("Kayda geçti");
  });
});
