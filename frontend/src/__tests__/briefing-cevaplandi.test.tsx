/**
 * An answered briefing is not asked again: the server returns what was answered, the screen says what is on
 * record (and, for "Yaptım", that it is the owner's own statement), and offers "Değiştir" instead of the three
 * buttons. A reload shows the same, because the answer comes from the server, not from the page's memory.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getMondayBriefing = vi.fn();
const respondToMondayBriefing = vi.fn();
vi.mock("@/lib/api/briefing", () => ({
  getMondayBriefing: (...args: unknown[]) => getMondayBriefing(...args),
  respondToMondayBriefing: (...args: unknown[]) => respondToMondayBriefing(...args),
  // The release card (BriefingRelease) has its own test; here the briefing has no e-mail.
  getBriefingDeliveries: () => Promise.resolve([]),
  releaseMondayBriefing: vi.fn(),
}));
vi.mock("@/lib/api/orgs", async () => (await import("./dashboard-mocks")).orgsModule);

// The Monday screen also shows the route and the count of waiting decisions.
const getCashRadar = vi.fn();
const getProposedSettlements = vi.fn();
const getPossibleDuplicates = vi.fn();
const listPlanChanges = vi.fn();
vi.mock("@/lib/api/ledger", () => ({
  getCashRadar: (...a: unknown[]) => getCashRadar(...a),
  getProposedSettlements: (...a: unknown[]) => getProposedSettlements(...a),
  getPossibleDuplicates: (...a: unknown[]) => getPossibleDuplicates(...a),
}));
// The promised-collections section (the same one as /bu-hafta) reads the chase marks.
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: () => Promise.resolve({ can_mark: true, marks: [], customer_delays: [] }),
  markReceivableChased: vi.fn(),
  undoReceivableChase: vi.fn(),
}));
vi.mock("@/lib/api/planChanges", () => ({
  listPlanChanges: (...a: unknown[]) => listPlanChanges(...a),
}));

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import { membershipSpies, membershipsFor } from "./dashboard-mocks";
import BultenPage from "@/app/(dashboard)/bulten/page";

const briefing = (over: Record<string, unknown> = {}) => ({
  briefing_id: "brief_org1_202505",
  org_id: "org1",
  week_start: "2025-02-01",
  week_end: "2025-02-07",
  starting_cash_cents: 100_000_00,
  net_change_cents: -20_000_00,
  end_balance_cents: 80_000_00,
  approaching_title: "Demir Çelik A.Ş.",
  approaching_amount_cents: 40_000_00,
  approaching_date: "2025-02-04",
  action_type: "collect",
  action_title: "Örnek Müşteri Ltd.'den tahsilatı öne çek",
  action_detail: "Vadesi 5 Şubat.",
  action_amount_cents: 20_000_00,
  sentence_radar: "Bu hafta net nakit pozisyonunuzda 20.000,00 TL azalış var; tahmini hafta sonu bakiyesi 80.000,00 TL.",
  sentence_obligation: "En yakın ödeme: Demir Çelik A.Ş., 40.000,00 TL, 4 Şubat.",
  sentence_action: "Önce şunu yapın: Örnek Müşteri Ltd.'den tahsilatı öne çekin.",
  full_text: "",
  verified: true,
  fallback_used: false,
  balance_known: true,
  has_data: true,
  balance_as_of: "2025-01-30",
  balance_age_days: 2,
  balance_stale: false,
  runway_status: "computed",
  runway_months: 4,
  runway_level: "warning",
  runway_basis: "known",
  runway_attention: false,
  runway_line: "Uyarı: Nakit pisti yaklaşık 4,0 ay (31 Mart 2026 ekstresindeki kasa ₺120.000,00).",
  fingerprint: "fp-seen",
  ...over,
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 30_000 }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <BultenPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  membershipSpies.getMemberships.mockResolvedValue(membershipsFor("owner"));
  getMondayBriefing.mockReset();
  respondToMondayBriefing.mockReset();
  getCashRadar.mockReset();
  getCashRadar.mockResolvedValue({ weeks: [], starting_cash_cents: null });
  getProposedSettlements.mockReset();
  getProposedSettlements.mockResolvedValue([]);
  getPossibleDuplicates.mockReset();
  getPossibleDuplicates.mockResolvedValue([]);
  listPlanChanges.mockReset();
  listPlanChanges.mockResolvedValue({ changes: [], canDecide: false });
});


describe("Cevaplanmış bülten", () => {
  it("shows what is on record instead of the three buttons, and changes it only when asked", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ answer: { response: "done", label: "Yaptım", answered_at: "2025-02-01T09:00:00Z", decision_id: "d1" } }));
    respondToMondayBriefing.mockResolvedValue({ decision_id: "d1", status: "open", chosen_option_label: "Ertele", briefing_id: "brief_org1_202505" });
    show();
    expect(await screen.findByText("Yanıtınız kayıtlı: Yaptım.")).toBeTruthy();
    expect(screen.getByText(/Yaptığını bildirdin/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Yaptım" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Gerek yok" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Değiştir" }));
    fireEvent.click(await screen.findByRole("button", { name: "Ertele" }));
    await waitFor(() => expect(respondToMondayBriefing).toHaveBeenCalledWith("deferred", "2025-02-01", "fp-seen"));
  });

  it("asks while nothing is answered", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ answer: null }));
    show();
    expect(await screen.findByRole("button", { name: "Yaptım" })).toBeTruthy();
    expect(screen.queryByText(/Yanıtınız kayıtlı/)).toBeNull();
  });
});
