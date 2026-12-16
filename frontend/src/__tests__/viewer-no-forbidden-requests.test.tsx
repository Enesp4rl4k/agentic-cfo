/**
 * A read-only member (viewer) is not shown screens whose every request the server refuses (403 in the console):
 * the decision record, the accountant queue, the privacy overview say "no permission" and ask for nothing, and the
 * calendar does not ask for the pending plan changes. The shell's own allowlist is `viewer-shell.test.tsx`.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { api, history, plans, ledger } = vi.hoisted(() => ({
  api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
  history: { listHistory: vi.fn(), downloadHistory: vi.fn(), getDigest: vi.fn() },
  plans: { listPlanChanges: vi.fn(), proposePlanChange: vi.fn(), decidePlanChange: vi.fn() },
  ledger: { getCashRadar: vi.fn() },
}));
vi.mock("next-auth/react", () => ({ useSession: () => ({ status: "authenticated", data: { user: { role: "viewer" } } }) }));
vi.mock("@/lib/api/client", () => ({ apiClient: api, apiErrorMessage: () => "x", API_MESSAGES: {} }));
vi.mock("@/lib/api/decisionHistory", async (orig) => ({ ...(await orig<object>()), ...history }));
vi.mock("@/lib/api/planChanges", () => plans);
vi.mock("@/lib/api/ledger", () => ledger);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import DecisionHistoryPage from "@/app/(dashboard)/kararlar/page";
import PrivacySettingsPage from "@/app/(dashboard)/settings/privacy/page";
import SmmmPage from "@/app/(dashboard)/smmm/page";
import TakvimPage from "@/app/(dashboard)/takvim/page";
import { radar } from "./radar-fixtures";

const wrap = (ui: React.ReactElement) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);

beforeEach(() => vi.clearAllMocks());

describe("a read-only member", () => {
  it.each([
    ["the decision record", DecisionHistoryPage],
    ["the privacy overview", PrivacySettingsPage],
    ["the accountant workspace", SmmmPage],
  ])("is told so on %s and nothing is requested", async (_name, Page) => {
    wrap(<Page />);
    expect((await screen.findByTestId("no-permission")).textContent).toContain("rolünüz: İzleyici");
    expect(api.get).not.toHaveBeenCalled();
    expect(history.listHistory).not.toHaveBeenCalled();
    expect(history.getDigest).not.toHaveBeenCalled();
  });

  it("does not ask the calendar's page for the pending plan changes", async () => {
    ledger.getCashRadar.mockResolvedValue(radar());
    wrap(<TakvimPage />);
    await waitFor(() => expect(ledger.getCashRadar).toHaveBeenCalled());
    expect(plans.listPlanChanges).not.toHaveBeenCalled();
  });
});
