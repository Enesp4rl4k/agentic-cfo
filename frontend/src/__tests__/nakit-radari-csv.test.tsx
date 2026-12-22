/** The radar's "CSV indir": on the weekly table, asking the server for the file, absent when there is nothing to export. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getCashRadar = vi.fn();
const downloadBlob = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api/ledger", () => ({
  getAssumedSettlements: vi.fn().mockResolvedValue([]),
  undoSettlement: vi.fn(),
  getCashRadar: (...a: unknown[]) => getCashRadar(...a),
  getMondayBriefing: vi.fn().mockResolvedValue(null),
  respondToMondayBriefing: vi.fn(),
}));
vi.mock("@/lib/api/briefing", () => ({ getMondayBriefing: vi.fn().mockResolvedValue(null), respondToMondayBriefing: vi.fn() }));
vi.mock("@/lib/api/consolidation", () => ({ getConsolidatedRadar: vi.fn() }));
vi.mock("@/components/privacy/types", () => ({ downloadBlob }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: "tr-TR", base_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, hasTrPack: true, focusMode: true, sizeProfile: "micro",
    baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import NakitRadariPage from "@/app/(dashboard)/nakit-radari/page";
import { radar, week } from "./radar-fixtures";

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><NakitRadariPage /></QueryClientProvider>);
}

beforeEach(() => {
  getCashRadar.mockReset();
  getCashRadar.mockResolvedValue(radar());
  downloadBlob.mockReset();
  downloadBlob.mockResolvedValue(undefined);
});

describe("Nakit radarı CSV", () => {
  it("downloads the server's file, named by the radar's date", async () => {
    show();
    fireEvent.click(await screen.findByRole("button", { name: "CSV indir" }));
    expect(downloadBlob).toHaveBeenCalledWith(expect.any(Function), "/ledger/cash-radar.csv", "nakit-radari-2025-01-01.csv");
    expect(screen.queryByRole("alert", { name: /indirilemedi/ })).toBeNull();
  });

  it("says so when the file cannot be downloaded", async () => {
    downloadBlob.mockRejectedValue(new Error("offline"));
    show();
    fireEvent.click(await screen.findByRole("button", { name: "CSV indir" }));
    await waitFor(() => expect(screen.getByText("Dosya indirilemedi.")).toBeTruthy());
  });

  it("offers no file when the radar is empty", async () => {
    getCashRadar.mockResolvedValue(radar({
      starting_cash_cents: null, starting_cash_as_of: null, shortfall: null, overdue_receivables: [],
      undated_receivables_cents: 0, undated_payables_cents: 0, beyond_horizon_cents: 0,
      weeks: [week(1, { inflow_cents: 0, outflow_cents: 0 })],
    }));
    show();
    await screen.findByText("Henüz açık fatura ya da banka bakiyesi yok.");
    expect(screen.queryByRole("button", { name: "CSV indir" })).toBeNull();
  });
});
