/**
 * /bulten shows the customers' promised collections, the same section as /bu-hafta (the API carries `promises` on
 * the briefing; only the week screen drew them). The rules are the section's own: nothing promised is said in words,
 * a read-only member's briefing carries none and sees no section, and no day is printed as `2026-12-18`.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getMondayBriefing = vi.fn();
vi.mock("@/lib/api/briefing", () => ({
  getMondayBriefing: (...a: unknown[]) => getMondayBriefing(...a),
  respondToMondayBriefing: vi.fn(),
  getBriefingDeliveries: () => Promise.resolve([]),
  releaseMondayBriefing: vi.fn(),
}));
vi.mock("@/lib/api/orgs", async () => (await import("./dashboard-mocks")).orgsModule);
vi.mock("@/lib/api/ledger", () => ({
  getCashRadar: () => Promise.resolve({ anchor_date: "2026-12-15", weeks: [], starting_cash_cents: null }),
  getProposedSettlements: () => Promise.resolve([]),
  getPossibleDuplicates: () => Promise.resolve([]),
}));
vi.mock("@/lib/api/planChanges", () => ({ listPlanChanges: () => Promise.resolve({ changes: [], canDecide: false }) }));
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: () => Promise.resolve({ can_mark: true, marks: [], customer_delays: [] }),
  markReceivableChased: vi.fn(),
  undoReceivableChase: vi.fn(),
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import { membershipSpies, membershipsFor } from "./dashboard-mocks";
import BultenPage from "@/app/(dashboard)/bulten/page";

const group = (items: unknown[] = []) => ({ items, totals: items.length ? [{ currency: "TRY", count: items.length, amount_cents: 88_000_00 }] : [] });
const item = (over: Record<string, unknown> = {}) => ({
  open_item_id: "oi-1", counterparty: "Mor Dış Ticaret AŞ", amount_cents: 88_000_00, currency: "TRY", promised_on: "2026-12-18",
  recorded_on: "2026-12-10", recorded_by: "Ayşe", moved: 0, matched_on: null, days_since_promise: null, path: "/bu-hafta#soz-oi-1", ...over,
});
const briefing = (promises: unknown) => ({
  briefing_id: "b1", org_id: "org1", week_start: "2026-12-15", week_end: "2026-12-21", starting_cash_cents: 100_000_00, net_change_cents: 0,
  end_balance_cents: 100_000_00, approaching_title: null, approaching_amount_cents: 0, approaching_date: null, action_type: "none",
  action_title: "", action_detail: "", action_amount_cents: 0, sentence_radar: "Bu hafta nakit değişmiyor.", sentence_obligation: "Yaklaşan ödeme yok.",
  sentence_action: "", full_text: "", verified: true, fallback_used: false, balance_known: true, has_data: true, balance_as_of: "2026-12-14",
  balance_age_days: 1, balance_stale: false, runway_status: "no_balance", ledger_update: null, fingerprint: "fp", promises,
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><BultenPage /></QueryClientProvider>);
}

beforeEach(() => {
  membershipSpies.getMemberships.mockResolvedValue(membershipsFor("owner"));
  getMondayBriefing.mockReset();
});

describe("/bulten: promised collections", () => {
  it("draws the section the API carries, with the promised day in words", async () => {
    getMondayBriefing.mockResolvedValue(briefing({
      week_start: "2026-12-15", week_end: "2026-12-21", previous_week_start: "2026-12-08",
      this_week: group([item()]), broken: group([item({ open_item_id: "oi-2", counterparty: "Mavi Tekstil", promised_on: "2026-12-10", days_since_promise: 5 })]),
      kept: group(), is_empty: false,
    }));
    show();
    expect(await screen.findByTestId("promised-this_week")).toBeTruthy();
    expect(screen.getByTestId("promised-broken")).toBeTruthy();
    expect(screen.getByText(/Mor Dış Ticaret AŞ/)).toBeTruthy();
    expect(screen.getByText(/18 Aralık/)).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/\d{4}-\d{2}-\d{2}/);
  });

  it("nothing promised says so in words, as on the week screen", async () => {
    getMondayBriefing.mockResolvedValue(briefing({
      week_start: "2026-12-15", week_end: "2026-12-21", previous_week_start: "2026-12-08",
      this_week: group(), broken: group(), kept: group(), is_empty: true,
    }));
    show();
    expect(await screen.findByText("Bu hafta ve geçen hafta için kayıtlı bir tahsilat sözü yok.")).toBeTruthy();
    expect(screen.queryByTestId("promised-this_week")).toBeNull();
  });

  it("a briefing with no promises section (a read-only member's) draws none", async () => {
    getMondayBriefing.mockResolvedValue(briefing(null));
    show();
    expect(await screen.findByText("Bu hafta nakit değişmiyor.")).toBeTruthy();
    expect(screen.queryByTestId("promised-this_week")).toBeNull();
    expect(screen.queryByRole("region", { name: /Söz verilen/ })).toBeNull();
  });
});
