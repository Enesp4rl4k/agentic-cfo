/**
 * A refused request is "no permission", never "no data".
 *
 * Each list that used to turn a failed request into its empty text is checked three ways:
 * 403 -> the permission sentence with the person's role, 200 with nothing -> the empty text,
 * 500 -> the failure text. One shared piece (`no-permission-notice`) draws the first and third.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useSession } from "next-auth/react";

import { getMessages } from "@/lib/i18n";

const { dec, tx } = vi.hoisted(() => ({
  dec: { listDecisions: vi.fn(), createDecision: vi.fn(), measureOutcome: vi.fn() },
  tx: { result: { data: undefined as unknown, isLoading: false, isError: false, error: null as unknown } },
}));
vi.mock("@/lib/api/decisions", () => dec);
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "o", name: "T", locale: "tr-TR", base_currency: "TRY", base_currency_confirmed: true, effective_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, locale: "tr-TR",
  }),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=job-1") }));
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({ data: [], isLoading: false }),
  useTransactions: () => tx.result,
  useCorrectCategory: () => ({ mutate: vi.fn(), isPending: false }),
}));

import { DecisionLogPanel } from "@/components/ui/decision-log-panel";
import TransactionsPage from "@/app/(dashboard)/transactions/page";
import { NoPermissionNotice, RequestFailureNotice } from "@/components/ui/no-permission-notice";

const tr = getMessages("tr");
const refused = Object.assign(new Error("forbidden"), { status: 403 });
const broken = Object.assign(new Error("boom"), { status: 500 });

function actAs(role: string) {
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u1", email: "a@b.c", role, orgId: "org1" }, accessToken: "tok" },
    status: "authenticated",
  } as never);
}
const wrap = (ui: React.ReactElement) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);

beforeEach(() => {
  vi.clearAllMocks();
  actAs("analyst");
  tx.result = { data: undefined, isLoading: false, isError: false, error: null };
});

describe("NoPermissionNotice", () => {
  it("names the person's role", () => {
    render(<NoPermissionNotice />);
    expect(screen.getByTestId("no-permission").textContent).toBe(tr.roleGate.noSectionRole.replace("{role}", "Analist"));
  });

  it("falls back to the plain sentence without a role", () => {
    vi.mocked(useSession).mockReturnValue({ data: null, status: "unauthenticated" } as never);
    render(<NoPermissionNotice />);
    expect(screen.getByTestId("no-permission").textContent).toBe(tr.roleGate.noSection);
  });

  it("RequestFailureNotice picks by status", () => {
    const { rerender } = render(<RequestFailureNotice error={refused} message="x" />);
    expect(screen.getByTestId("no-permission")).toBeTruthy();
    rerender(<RequestFailureNotice error={broken} message="x" />);
    expect(screen.queryByTestId("no-permission")).toBeNull();
    expect(screen.getByRole("alert").textContent).toBe("x");
  });
});

describe("DecisionLogPanel", () => {
  it("403 says no permission, not 'no decisions'", async () => {
    dec.listDecisions.mockRejectedValue(refused);
    wrap(<DecisionLogPanel />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(/Kayıtlı karar yok/)).toBeNull();
  });
  it("200 with nothing shows the empty text", async () => {
    dec.listDecisions.mockResolvedValue([]);
    wrap(<DecisionLogPanel />);
    expect(await screen.findByText(/Kayıtlı karar yok/)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
  it("500 shows the failure text", async () => {
    dec.listDecisions.mockRejectedValue(broken);
    wrap(<DecisionLogPanel />);
    expect((await screen.findByRole("alert")).textContent).toBe(tr.roleGate.loadFailed);
    expect(screen.queryByText(/Kayıtlı karar yok/)).toBeNull();
  });
});

describe("transactions page", () => {
  it("403 says no permission, not 'no analysis yet'", () => {
    tx.result = { data: undefined, isLoading: false, isError: true, error: refused };
    wrap(<TransactionsPage />);
    expect(screen.getByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.transactionsPage.emptyTitle)).toBeNull();
  });
  it("no data and no error keeps the empty state", () => {
    wrap(<TransactionsPage />);
    expect(screen.getByText(tr.transactionsPage.emptyTitle)).toBeTruthy();
  });
  it("500 shows the failure text", () => {
    tx.result = { data: undefined, isLoading: false, isError: true, error: broken };
    wrap(<TransactionsPage />);
    expect(screen.getByRole("alert").textContent).toBe(tr.roleGate.loadFailed);
    expect(screen.queryByText(tr.transactionsPage.emptyTitle)).toBeNull();
  });
});
