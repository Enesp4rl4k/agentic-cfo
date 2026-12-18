/**
 * Nakit rotası in the pilot (focus mode): no closed feature on it.
 *
 * Pilot rehearsal 6, finding 2: "Konsolide Grup Görünümü" asked a route that does not exist (404, the lower half of the page
 * went blank, no message) and "Senaryoyu Simüle Et" asked another (404, nothing happened). Both belong to closed features
 * (group consolidation, the Monte Carlo what-if); the pilot's view of this screen has neither.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const state = vi.hoisted(() => ({ focus: true, loading: false }));
const getCashRadar = vi.fn();
const getConsolidatedRadar = vi.hoisted(() => vi.fn());
const simulateWhatIf = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api/ledger", () => ({
  getAssumedSettlements: vi.fn().mockResolvedValue([]),
  undoSettlement: vi.fn(),
  getCashRadar: (...a: unknown[]) => getCashRadar(...a),
  getMondayBriefing: vi.fn().mockResolvedValue(null),
  respondToMondayBriefing: vi.fn(),
}));
vi.mock("@/lib/api/briefing", () => ({ getMondayBriefing: vi.fn().mockResolvedValue(null), respondToMondayBriefing: vi.fn() }));
vi.mock("@/lib/api/consolidation", () => ({ getConsolidatedRadar }));
vi.mock("@/lib/api/simulation", () => ({ simulateWhatIf }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: "tr-TR", base_currency: "TRY" },
    loading: state.loading, error: null, refresh: () => {}, hasTrPack: true, focusMode: state.focus, sizeProfile: "micro",
    baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import NakitRadariPage from "@/app/(dashboard)/nakit-radari/page";
import { radar } from "./radar-fixtures";

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><NakitRadariPage /></QueryClientProvider>);
}

beforeEach(() => {
  state.focus = true;
  state.loading = false;
  getCashRadar.mockReset();
  getCashRadar.mockResolvedValue(radar());
  getConsolidatedRadar.mockReset();
  simulateWhatIf.mockReset();
});

describe("Nakit rotası in focus mode", () => {
  it("draws neither the group view toggle nor the what-if calculator, and asks nothing of their routes", async () => {
    show();
    await screen.findByText("Başlangıç nakdi");
    expect(screen.queryByText("Konsolide Grup Görünümü")).toBeNull();
    expect(screen.queryByText("Bireysel Şirket")).toBeNull();
    expect(screen.queryByText("Ya Olursa? Senaryo Hesaplayıcı")).toBeNull();
    expect(screen.queryByText("Senaryoyu Simüle Et")).toBeNull();
    expect(getConsolidatedRadar).not.toHaveBeenCalled();
    expect(simulateWhatIf).not.toHaveBeenCalled();
  });

  it("draws nothing of them until the company's settings are known either", async () => {
    state.loading = true;
    show();
    await screen.findByText("Başlangıç nakdi");
    expect(screen.queryByText("Konsolide Grup Görünümü")).toBeNull();
    expect(screen.queryByText("Ya Olursa? Senaryo Hesaplayıcı")).toBeNull();
  });

  it("a company without focus mode still has them", async () => {
    state.focus = false;
    show();
    await screen.findByText("Başlangıç nakdi");
    expect(screen.getByText("Konsolide Grup Görünümü")).toBeTruthy();
    expect(screen.getByText("Ya Olursa? Senaryo Hesaplayıcı")).toBeTruthy();
  });
});
