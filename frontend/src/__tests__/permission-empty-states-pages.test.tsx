/**
 * Same rule as permission-empty-states.test.tsx for three more lists that read their empty text
 * from a failed request: the notification list, the ERP sync-log list and the inbound-mail list.
 * 403 -> permission sentence, 200 empty -> the empty text, 500 -> the failure text.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { getMessages } from "@/lib/i18n";

const { notif, logs, veri } = vi.hoisted(() => ({
  notif: { r: {} as Record<string, unknown> },
  logs: { r: {} as Record<string, unknown> },
  veri: { epostaAdresi: vi.fn(), gelenEpostalar: vi.fn(), epostaAdresiYenile: vi.fn() },
}));
vi.mock("@/hooks/useNotifications", () => ({
  useNotifications: () => notif.r,
  useMarkRead: () => ({ mutate: vi.fn() }),
  useMarkAllRead: () => ({ mutate: vi.fn(), isPending: false }),
  useDeleteNotification: () => ({ mutate: vi.fn() }),
  useNotificationPreferences: () => ({ data: undefined }),
  useUpdatePreferences: () => ({ mutate: vi.fn(), isPending: false }),
  useTestSlack: () => ({ mutate: vi.fn(), isPending: false, isError: false }),
}));
vi.mock("@/hooks/useERP", async (orig) => ({
  ...(await orig<typeof import("@/hooks/useERP")>()),
  useERPIntegrations: () => ({ data: { integrations: [] }, isLoading: false, refetch: vi.fn() }),
  useERPSyncLogs: () => logs.r,
}));
vi.mock("@/lib/api/veri", () => veri);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/components/integrations/EFaturaCard", () => ({ EFaturaCard: () => null }));
vi.mock("@/components/integrations/ParasutKarti", () => ({ ParasutKarti: () => null }));

import NotificationsPage from "@/app/(dashboard)/notifications/page";
import IntegrationsPage from "@/app/(dashboard)/integrations/page";
import { EpostaKutusu } from "@/components/veri/EpostaKutusu";

const tr = getMessages("tr");
const refused = Object.assign(new Error("forbidden"), { status: 403 });
const broken = Object.assign(new Error("boom"), { status: 500 });
const wrap = (ui: React.ReactElement) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);

beforeEach(() => vi.clearAllMocks());

describe("notifications list", () => {
  const state = (over: Record<string, unknown>) => ({ data: undefined, isLoading: false, isError: false, error: null, ...over });
  it("403 -> permission sentence", () => {
    notif.r = state({ isError: true, error: refused });
    wrap(<NotificationsPage />);
    expect(screen.getByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.notifications.empty)).toBeNull();
  });
  it("200 empty -> empty text", () => {
    notif.r = state({ data: { notifications: [], unread_count: 0 } });
    wrap(<NotificationsPage />);
    expect(screen.getByText(tr.notifications.empty)).toBeTruthy();
  });
  it("500 -> failure text", () => {
    notif.r = state({ isError: true, error: broken });
    wrap(<NotificationsPage />);
    expect(screen.getByRole("alert").textContent).toBe(tr.roleGate.loadFailed);
    expect(screen.queryByText(tr.notifications.empty)).toBeNull();
  });
});

describe("ERP sync logs", () => {
  const state = (over: Record<string, unknown>) => ({ data: undefined, isLoading: false, isError: false, error: null, ...over });
  it("403 -> permission sentence", () => {
    logs.r = state({ isError: true, error: refused });
    wrap(<IntegrationsPage />);
    expect(screen.getByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.integrations.file.empty)).toBeNull();
  });
  it("200 empty -> empty text", () => {
    logs.r = state({ data: { logs: [] } });
    wrap(<IntegrationsPage />);
    expect(screen.getByText(tr.integrations.file.empty)).toBeTruthy();
  });
  it("500 -> failure text", () => {
    logs.r = state({ isError: true, error: broken });
    wrap(<IntegrationsPage />);
    expect(screen.getByRole("alert").textContent).toBe(tr.roleGate.loadFailed);
  });
});

describe("inbound mail list", () => {
  const open = { acik: true, adres: "x@y.z" };
  it("403 -> permission sentence", async () => {
    veri.epostaAdresi.mockResolvedValue(open);
    veri.gelenEpostalar.mockRejectedValue(refused);
    wrap(<EpostaKutusu />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.baglan.email.inboxEmpty)).toBeNull();
  });
  it("200 empty -> empty text", async () => {
    veri.epostaAdresi.mockResolvedValue(open);
    veri.gelenEpostalar.mockResolvedValue([]);
    wrap(<EpostaKutusu />);
    expect(await screen.findByText(tr.baglan.email.inboxEmpty)).toBeTruthy();
  });
  it("500 -> failure text", async () => {
    veri.epostaAdresi.mockResolvedValue(open);
    veri.gelenEpostalar.mockRejectedValue(broken);
    wrap(<EpostaKutusu />);
    expect((await screen.findByRole("alert")).textContent).toBe(tr.roleGate.loadFailed);
  });
});
