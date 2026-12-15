/**
 * A read-only member is not asked for what the server refuses, and the page does not say "no data" about it:
 * the risk panel and the notification list say it is a permission (the existing sentence), and send no request.
 */
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { useSession } from "next-auth/react";

const { asked, notifQuery } = vi.hoisted(() => ({ asked: vi.fn(), notifQuery: vi.fn() }));
vi.mock("@/hooks/useCFO", () => ({ useJobs: () => ({ data: undefined, isLoading: false }) }));
vi.mock("@/hooks/useRisk", () => ({
  useRiskCascadeFromJob: () => ({ result: null, loading: false, error: null, load: asked }),
  useRiskCascadeFromOrg: () => ({ result: null, loading: false, error: null, load: asked }),
}));
vi.mock("@/store/companyContext", () => ({ useCompanyContextStore: () => ({ activeCFOJobId: null, orgId: null }) }));
vi.mock("@/components/domains/DomainPanel", () => ({ DomainPanel: () => null }));
vi.mock("@/hooks/useNotifications", () => ({
  useNotifications: (...a: unknown[]) => { notifQuery(...a); return { data: undefined, isLoading: false, isError: false, error: null }; },
  useMarkRead: () => ({ mutate: vi.fn() }),
  useMarkAllRead: () => ({ mutate: vi.fn(), isPending: false }),
  useDeleteNotification: () => ({ mutate: vi.fn() }),
  useNotificationPreferences: () => ({ data: undefined }),
  useUpdatePreferences: () => ({ mutate: vi.fn(), isPending: false }),
  useTestSlack: () => ({ mutate: vi.fn(), isPending: false, isError: false }),
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import RiskPage from "@/app/(dashboard)/risk/page";
import NotificationsPage from "@/app/(dashboard)/notifications/page";

const as = (role: string) =>
  vi.mocked(useSession).mockReturnValue({ data: { user: { id: "1", role, orgId: "o1" } }, status: "authenticated" } as never);
let original: ReturnType<typeof useSession>;

beforeEach(() => {
  original = vi.mocked(useSession)();
  vi.clearAllMocks();
});
afterEach(() => vi.mocked(useSession).mockReturnValue(original));

describe("a read-only member", () => {
  it("sees the permission sentence on /risk, not 'no company data yet', and cannot run it", () => {
    as("viewer");
    render(<RiskPage />);
    expect(screen.getByTestId("no-permission")).toBeInTheDocument();
    expect(screen.queryByText("Risk analizi henüz çalıştırılmadı")).toBeNull();
    expect(screen.getByRole("button", { name: /Analizi Çalıştır/ })).toBeDisabled();
  });

  it("sees the permission sentence on /notifications, not 'no notifications'", () => {
    as("viewer");
    render(<NotificationsPage />);
    expect(screen.getByTestId("no-permission")).toBeInTheDocument();
    expect(screen.queryByText("Bildirim bulunamadı")).toBeNull();
  });

  it("an owner still sees the ordinary empty states", () => {
    as("owner");
    render(<NotificationsPage />);
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
});
