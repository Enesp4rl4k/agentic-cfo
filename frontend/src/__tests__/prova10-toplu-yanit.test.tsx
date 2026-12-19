/** Prova 10 bulgu 3: "Başka hesap" with 5 rows is ONE request (one decision, one undo), not five. */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ledgerSpies, planChangeSpies, renderWithQuery } from "./dashboard-mocks";

vi.mock("@/lib/api/ledger", async () => (await import("./dashboard-mocks")).ledgerModule);
const { getProposedSettlements, getPossibleDuplicates, resolveDuplicate, resolveDuplicatesTogether } = ledgerSpies;
vi.mock("@/lib/api/planChanges", async () => (await import("./dashboard-mocks")).planChangesModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/lib/api/heldAnalyses", () => ({ listHeldAnalyses: async () => [], rejectAnalysis: vi.fn() }));
vi.mock("@/lib/api/heldRows", () => ({ listHeldRows: async () => [] }));
vi.mock("@/lib/api/agentReview", () => ({ getReviewQueue: async () => [], approveHeldJob: vi.fn(), rejectHeldJob: vi.fn() }));

import OnayPage from "@/app/(dashboard)/onay/page";

const row = (id: string) => ({
  id, transaction_date: "2026-12-01", amount_cents: 100_00, direction: "income", description: id, reason: "account_not_stated",
  account_question: { job_id: "j1", this_file: "e5.csv", other_file: "e4.csv", this_states_account: false }, matches: [],
});

beforeEach(() => {
  for (const fn of [getProposedSettlements, getPossibleDuplicates, resolveDuplicate, resolveDuplicatesTogether]) fn.mockReset();
  planChangeSpies.listPlanChanges.mockReset().mockResolvedValue({ changes: [], canDecide: false });
  getProposedSettlements.mockResolvedValue([]);
  resolveDuplicatesTogether.mockResolvedValue(undefined);
});

describe("tek yanıt, tek istek", () => {
  it("Başka hesap for five rows sends one grouped request with all five ids", async () => {
    getPossibleDuplicates.mockResolvedValue(["a", "b", "c", "d", "e"].map(row));
    const user = userEvent.setup();
    renderWithQuery(<OnayPage />);
    await user.click(await screen.findByRole("button", { name: "Başka hesap: 5 satır eklenir" }));
    await waitFor(() => expect(resolveDuplicatesTogether).toHaveBeenCalledTimes(1));
    expect(resolveDuplicatesTogether).toHaveBeenCalledWith(["a", "b", "c", "d", "e"], "keep");
    expect(resolveDuplicate).not.toHaveBeenCalled();
  });
});

import { renderHook, waitFor as waitForHook } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useWaitingCounts } from "@/hooks/useWaitingCounts";

describe("karar sayısı", () => {
  it("five rows of one file's account question are one decision waiting, not five", async () => {
    getPossibleDuplicates.mockResolvedValue(["a", "b", "c", "d", "e"].map(row));
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = ({ children }: { children: React.ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    const { result } = renderHook(() => useWaitingCounts(), { wrapper });
    await waitForHook(() => expect(result.current.duplicates).toBe(1));
    expect(result.current.total).toBeGreaterThanOrEqual(1);
  });
});
