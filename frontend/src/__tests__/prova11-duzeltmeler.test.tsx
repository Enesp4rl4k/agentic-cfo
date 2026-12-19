/**
 * Prova 11: given cheques are labelled, the chart marks what rests on a cheque, money does not break across lines,
 * and one write refreshes every reader of the ledger (the radar AND the briefing) so no screen keeps the old first gap.
 */
import React from "react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { render } from "@testing-library/react";
import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

import { tr } from "@/lib/i18n/messages/tr";
import { RadarCurve } from "@/components/radar/RadarCurve";
import { ChequeLines } from "@/components/radar/ChequeLines";
import { LEDGER_READERS, invalidateLedgerReaders } from "@/hooks/useLedgerRefresh";
import { formatCurrency, formatCurrencyExact } from "@/lib/utils";
import { formatAmountText } from "@/lib/format-amount";
import { formatCurrency as dashboardFormat } from "@/lib/dashboard-utils";
import type { RadarWeek } from "@/lib/api/ledger";

const copy = tr.cashRadar;
const fmt = (v: number) => `₺${Math.round(v).toLocaleString("tr-TR")}`;
const week = (i: number, over: Record<string, unknown> = {}) => ({
  week: i + 1, start_date: "2027-01-01", end_date: "2027-01-07", end_balance_cents: (500_000 - i * 60_000) * 100,
  cheque_inflow_cents: 0, cheque_outflow_cents: 0, ...over,
}) as unknown as RadarWeek;

describe("bulgu 3: verdiğimiz çek tabloda etiketli", () => {
  it("a given cheque in a week's outflow says what it is, with its amount", () => {
    const { getByTestId } = render(<ChequeLines week={week(4, { cheque_outflow_cents: 20_000_00 })} side="out" copy={copy} fmt={fmt} />);
    expect(getByTestId("week-cheque-out").textContent).toBe("verdiğimiz çek/senet: ₺20.000");
  });

  it("a received cheque keeps its own label and a week without cheques draws nothing", () => {
    const a = render(<ChequeLines week={week(2, { cheque_inflow_cents: 50_000_00 })} side="in" copy={copy} fmt={fmt} />);
    expect(a.getByTestId("week-cheque-in").textContent).toBe("çek, tahsil edilirse: ₺50.000");
    const b = render(<ChequeLines week={week(1)} side="out" copy={copy} fmt={fmt} />);
    expect(b.container.textContent).toBe("");
  });
});

describe("bulgu 3: grafik çekin tahsil edildiğini varsaydığını işaretler", () => {
  const draw = (weeks: RadarWeek[]) => render(<RadarCurve weeks={weeks} known selected={null} onSelect={() => {}} copy={copy} fmt={fmt} locale="tr-TR" />);

  it("with a received cheque the line is dashed from the cheque week on and the legend says so", () => {
    const weeks = Array.from({ length: 13 }, (_, i) => week(i, i === 2 ? { cheque_inflow_cents: 50_000_00 } : {}));
    const { container, getByTestId } = draw(weeks);
    expect(getByTestId("curve-cheque-legend").textContent).toBe("Kesik çizgi: çek tahsil edilirse");
    const dashed = container.querySelector("[data-testid=curve-cheque-dashed]")!;
    expect(dashed.getAttribute("stroke-dasharray")).toBeTruthy();
    // 13 points; the solid part ends before the cheque week (index 2), the dashed part starts one point earlier and reaches the end
    expect(dashed.getAttribute("points")!.trim().split(" ")).toHaveLength(13 - 1);
  });

  it("without a received cheque there is no legend and no dashed part", () => {
    const { container, queryByTestId } = draw(Array.from({ length: 13 }, (_, i) => week(i)));
    expect(queryByTestId("curve-cheque-legend")).toBeNull();
    expect(container.querySelector("[data-testid=curve-cheque-dashed]")).toBeNull();
  });

  it("a given cheque alone does not mark the line: it is certain money out", () => {
    const { queryByTestId } = draw(Array.from({ length: 13 }, (_, i) => week(i, i === 4 ? { cheque_outflow_cents: 20_000_00 } : {})));
    expect(queryByTestId("curve-cheque-legend")).toBeNull();
  });
});

describe("bulgu 4: para satırdan satıra bölünmez", () => {
  const breakable = /[-\u0020](?=[₺$€0-9])|^-/;
  it("a negative amount starts with a real minus sign, never a hyphen that can end a line", () => {
    for (const out of [formatCurrency(-25_748, "TRY", "tr-TR"), formatCurrencyExact(-25_748.5, "TRY", "tr-TR"), formatAmountText(-25_748, "TRY", "tr-TR"), dashboardFormat(-25_748, "TRY", "tr-TR")]) {
      expect(out.startsWith("\u2212")).toBe(true);
      expect(out).not.toMatch(breakable);
      expect(out).toContain("25.748");
    }
  });

  it("the space of a symbol-after-number form is a no-break space", () => {
    expect(formatCurrency(1_500, "USD", "tr-TR")).not.toContain(" ");
    expect(formatCurrency(12_000, null, "tr-TR")).toBe("12.000");
  });
});

describe("bulgu 1: bir yazma, hesaplanmış her okuyucuyu yeniler", () => {
  it("the radar and the briefing are asked again together after a cheque is added or cancelled", async () => {
    const client = new QueryClient();
    const spy = vi.spyOn(client, "invalidateQueries");
    await invalidateLedgerReaders(client);
    const keys = spy.mock.calls.map((c) => JSON.stringify((c[0] as { queryKey: unknown }).queryKey));
    expect(keys).toContain(JSON.stringify(["cash-radar"]));
    expect(keys).toContain(JSON.stringify(["monday-briefing"]));
    expect(LEDGER_READERS.length).toBe(keys.length);
  });
});

describe("bulgu 4: kâğıda yalnız sayfa basılır", () => {
  // The shell is too heavy to mount here; what is on paper is decided by these classes, so they are pinned in the source.
  const read = (p: string) => readFileSync(join(process.cwd(), p), "utf8");

  it("the top bar (search box, user chip, status), both menus and the notice strip are not printed", () => {
    const layout = read("src/app/(dashboard)/layout.tsx");
    expect(layout).toMatch(/<header className="[^"]*print:hidden/);
    expect(layout.match(/<aside/g)).toHaveLength(2);
    expect(layout).toMatch(/print:!hidden lg:flex/);
    expect(layout).toMatch(/bg-background text-foreground print:hidden"/);
    expect(layout).toContain('<div className="print:hidden"><OnboardingBanner /></div>');
    expect(read("src/components/privacy/NoticeGate.tsx")).toContain("text-muted-foreground print:hidden");
  });

  it("the question 'what did you do about the proposed work?' and its three buttons are not printed", () => {
    expect(read("src/components/bulten/BriefingAnswer.tsx")).toContain('<Card className="space-y-3 p-5 print:hidden">');
  });
});
