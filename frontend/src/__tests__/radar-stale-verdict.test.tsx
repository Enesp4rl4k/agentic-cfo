/**
 * /nakit-radari when the freshest statement is older than the staleness limit: no verdict at all (no "eksiye
 * düşmüyor", no "eksiye düşüyor", no gap card, no big figures), only what is missing and the way to a current
 * statement; and when a second account is stale next to a current one, it is listed apart and not summed.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { screen, within } from "@testing-library/react";

vi.mock("@/lib/api/ledger", async () => (await import("./dashboard-mocks")).ledgerModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => await import("./dashboard-mocks").then((m) => m.nextLinkModule));

import NakitRadariPage from "@/app/(dashboard)/nakit-radari/page";
import { ledgerSpies, noBasis, openingCashFixture, renderWithQuery } from "./dashboard-mocks";

const week = (n: number, close: number, outflow = 0) => ({
  week: n, start_date: `2025-02-${String(1 + 7 * (n - 1)).padStart(2, "0")}`, end_date: `2025-02-${String(7 * n).padStart(2, "0")}`,
  inflow_cents: 0, outflow_cents: outflow, net_cents: -outflow, end_balance_cents: close,
  receivables: [], payables: [], inflow_basis: noBasis, outflow_basis: noBasis,
});
const gap = { week: 2, week_start: "2025-02-08", week_end: "2025-02-14", shortfall_cents: 20_000_00, driver: "x", actions: [] };
const STALE = { ...openingCashFixture, balance_cents: 80_000_00, as_of: "2024-05-04", age_days: 274, stale: true };
const radar = (opening: Record<string, unknown>, over: Record<string, unknown> = {}) => ({
  anchor_date: "2025-02-01", starting_cash_cents: 80_000_00, starting_cash_as_of: opening.as_of ?? "2025-01-30",
  opening_cash: { ...openingCashFixture, balance_cents: 80_000_00, as_of: "2025-01-30", age_days: 2, ...opening },
  weeks: [week(1, 80_000_00), week(2, 60_000_00, 20_000_00)], shortfall: null,
  overdue_receivables: [], overdue_payables_cents: 0, undated_receivables_cents: 0, undated_payables_cents: 0, beyond_horizon_cents: 0,
  other_currency_items: 0, not_included: [], currency: "TRY", ...over,
});
const show = (r: unknown) => {
  ledgerSpies.getCashRadar.mockResolvedValue(r);
  return renderWithQuery(<NakitRadariPage />);
};
const VERDICT = /eksiye düşmüyor|eksiye düşüyor|Nakit açığı/;

beforeEach(() => {
  ledgerSpies.getCashRadar.mockReset();
});

describe("Nakit Radarı: an old freshest statement", () => {
  it("says what is missing instead of a verdict, with an upload link", async () => {
    show(radar(STALE));
    const headline = await screen.findByTestId("stale-verdict");
    expect(headline.textContent).toContain("Son ekstre 4 Mayıs 2024 — 274 gün önce. Bu haftanın nakit durumu bu veriyle söylenemez.");
    expect(within(headline).getByRole("link", { name: "Güncel ekstre yükle" }).getAttribute("href")).toBe("/baglan");
    expect(document.body.textContent).not.toMatch(VERDICT);
  });

  it("shows no big figures, no gap card and no 'no gap' line, even when the old route dips below zero", async () => {
    show(radar(STALE, { shortfall: gap, weeks: [week(1, 80_000_00), week(2, -20_000_00, 100_000_00)] }));
    await screen.findByTestId("stale-verdict");
    expect(screen.queryByText("En düşük kasa")).toBeNull();
    expect(screen.queryByText("Dönem sonu")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(document.body.textContent).not.toMatch(VERDICT);
  });

  it("labels the old balance as the last known one, not as the starting cash, and keeps the old-balance warning", async () => {
    show(radar(STALE));
    expect(await screen.findByText("Son bilinen bakiye")).toBeTruthy();
    expect(screen.queryByText("Başlangıç nakdi")).toBeNull();
    expect(screen.getByText("Bu bakiye 274 gün önceki ekstreye dayanıyor")).toBeTruthy();
  });

  it("still lists the known scheduled obligations, as movement not netted against a balance, and says so", async () => {
    show(radar(STALE, { weeks: [week(1, 80_000_00), week(2, 60_000_00, 20_000_00)] }));
    expect(await screen.findByTestId("stale-weeks-note")).toHaveTextContent("güncel bir bakiyeye karşı hesaplanmadı");
    expect(screen.getByText("Birikmiş hareket")).toBeTruthy();
    expect(screen.queryByText("Bakiye", { selector: "th" })).toBeNull();
    // The second week's closing is the movement (60.000 - 80.000 = -20.000), not the old balance.
    const cells = screen.getAllByTestId("balance-cell").map((c) => c.textContent);
    expect(cells[0]).toMatch(/0,00|^₺?0$/);
    expect(cells[1]).toContain("20.000");
    expect(cells.join(" ")).not.toContain("60.000");
  });

  it("keeps the verdict for a current balance", async () => {
    show(radar({}, { verdict: { state: "clear", evidence: "entered" } }));
    expect(await screen.findByText("Girilen kalemlere göre kasa 13 hafta içinde eksiye düşmüyor.")).toBeTruthy();
    expect(screen.queryByTestId("stale-verdict")).toBeNull();
    expect(screen.getByText("En düşük kasa")).toBeTruthy();
    expect(screen.getByText("Bakiye", { selector: "th" })).toBeTruthy();
  });
});

describe("Nakit Radarı: a stale second account next to a current one", () => {
  const left = { name: "banka_akbank_csv.csv", job_id: "j2", as_of: "2024-03-24", balance_cents: 5_975_960_13, currency: "TRY", behind_days: 267, age_days: 267 };
  const accounts = [{ name: "Garanti", job_id: "j1", as_of: "2025-01-30", balance_cents: 80_000_00, basis: "known", behind_days: 0, lagging: false, currency: "TRY", currency_assumed: false, gaps: [], identity_uncertain: false, statements: 1 }];

  it("names exactly what is summed and lists the old account apart, not added", async () => {
    show(radar({ accounts, left_out: [left] }));
    expect(await screen.findByText("1 hesap, 30 Ocak ekstresi")).toBeTruthy();
    const line = screen.getByTestId("left-out-accounts");
    expect(line.textContent).toContain("banka_akbank_csv.csv: son ekstre 24 Mart 2024 (267 gün önce), bakiyesi");
    expect(line.textContent).toContain("bakiyesi ₺5.975.960 —");
    expect(line.textContent).toContain("güncel olmadığı için kasaya eklenmedi.");
    expect(within(line).getByRole("link", { name: "Güncel ekstre yükle" }).getAttribute("href")).toBe("/baglan");
    expect(screen.getAllByText("₺80.000").length).toBeGreaterThan(0); // the starting cash is the current account's alone
  });

  it("shows no list when every account is current", async () => {
    show(radar({ accounts }));
    await screen.findByText("1 hesap, 30 Ocak ekstresi");
    expect(screen.queryByTestId("left-out-accounts")).toBeNull();
  });
});

describe("Nakit Radarı: the weekly table on a phone", () => {
  it("keeps the balance column pinned and drops the dates column below the sm breakpoint", async () => {
    show(radar({}));
    const header = (await screen.findByText("Bakiye", { selector: "th" })) as HTMLElement;
    expect(header.className).toContain("sticky");
    expect(header.className).toContain("right-0");
    const dates = screen.getByText("Tarihler", { selector: "th" });
    expect(dates.className).toContain("hidden");
    expect(dates.className).toContain("sm:table-cell");
    expect(screen.getAllByTestId("balance-cell")[0].className).toContain("sticky");
  });
});

describe("one rule drives every place that states the verdict", () => {
  const walk = (dir: string): string[] =>
    readdirSync(dir).flatMap((n) => {
      const f = join(dir, n);
      if (statSync(f).isDirectory()) return n === "__tests__" || n === "generated" ? [] : walk(f);
      return /\.(tsx?|ts)$/.test(n) ? [f] : [];
    });

  it("only the two components that read the verdict build the gap / no-gap sentences, and both read it from radar-verdict", () => {
    const users = walk("src").filter((f) => /\b(answerClear|answerGap|answerGapNoReceivables|noGap)\b/.test(readFileSync(f, "utf-8")) && !f.includes("i18n"));
    expect(users.map((f) => f.replace(/\\/g, "/")).sort()).toEqual(["src/components/radar/CashStatus.tsx", "src/components/radar/RadarAnswer.tsx"]);
    for (const f of users) expect(readFileSync(f, "utf-8")).toMatch(/from "@\/lib\/radar-verdict"/);
  });
});
