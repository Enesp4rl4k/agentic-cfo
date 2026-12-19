/**
 * Pilot rehearsal 5 (2026-12-18): five rehearsals each found new problems on screens that are not part of the pilot's
 * promise (upload, questions, weekly view, decision packet, approvals, their exports). A company in focus mode does not
 * reach those screens: not by the menu, not by a link, not by typing the address. It reads one plain sentence and the
 * way back to the week; the page behind it is not drawn, so it asks for nothing.
 */
import fs from "node:fs";
import path from "node:path";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useSession } from "next-auth/react";

const nav = vi.hoisted(() => ({ pathname: "/command-center", focus: true, loading: false }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => ({ get: () => null }),
  usePathname: () => nav.pathname,
}));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("@/components/ui/agent-chat-panel", () => ({ AgentChatPanel: () => null }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: "tr-TR", base_currency: "TRY" },
    loading: nav.loading, error: null, refresh: () => {}, hasTrPack: true, focusMode: nav.focus, sizeProfile: "micro",
    aiEnabled: false, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
vi.mock("@/hooks/useCFO", () => ({ useJobs: () => ({ data: [] }), useAnomalies: () => ({ data: undefined }) }));
vi.mock("@/lib/api/client", () => ({
  apiClient: {
    get: vi.fn(async (url: string) => {
      if (url === "/privacy/notices") return { data: { data: { must_accept: false } } };
      throw Object.assign(new Error("not found"), { status: 404 });
    }),
    post: vi.fn(),
    defaults: {},
  },
}));

import DashboardLayout from "@/app/(dashboard)/layout";
import { EXPERIMENTAL_HREFS, isExperimentalHref } from "@/lib/nav-items";

async function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(<QueryClientProvider client={client}><DashboardLayout><p>sayfa içeriği</p></DashboardLayout></QueryClientProvider>);
  await screen.findAllByRole("navigation");
  return view;
}

beforeEach(() => {
  nav.pathname = "/command-center";
  nav.focus = true;
  nav.loading = false;
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u1", email: "a@b.c", role: "owner", orgId: "org1" }, accessToken: "tok" },
    status: "authenticated",
  } as never);
});

describe("the experimental screens in focus mode", () => {
  it.each(["/command-center", "/simulation", "/pnl", "/cashflow", "/chat", "/analytics/monte-carlo", "/analytics", "/comparison", "/settings/alerts", "/smmm-onay"])(
    "%s shows one plain sentence and the way back, and nothing of the page",
    async (path) => {
      expect(EXPERIMENTAL_HREFS.some((h) => path === h || path.startsWith(`${h}/`))).toBe(true);
      nav.pathname = path;
      await mount();
      expect(screen.getByTestId("closed-in-pilot-page").textContent).toContain("Bu ekran pilotta kapalı");
      expect(screen.queryByText("sayfa içeriği")).toBeNull();
      expect(screen.queryByTestId("experimental-notice")).toBeNull();
      expect(screen.getByRole("link", { name: "Bu hafta ekranına dön" })).toHaveAttribute("href", "/bu-hafta");
    },
  );

  it("every screen under (dashboard) is the pilot's, open on purpose, or closed in focus mode (nothing is left open by forgetting)", () => {
    const root = path.resolve(__dirname, "../app/(dashboard)");
    const dirs = fs.readdirSync(root, { withFileTypes: true }).filter((d) => d.isDirectory() && fs.existsSync(path.join(root, d.name, "page.tsx")));
    // Open in focus mode on purpose (not part of the experimental screens): the pilot flow itself and the account pages.
    const openOnPurpose = new Set([
      "baglan", "baslangic", "bekleyen-kayitlar", "bu-hafta", "cek-senet", "kararlar", "musteriler", "nakit-radari", "onay", "reports",
      "takvim", "settings", "billing", "notifications", "pilot", "upload",
    ]);
    const forgotten = dirs.map((d) => `/${d.name}`).filter((h) => !openOnPurpose.has(h.slice(1)) && !isExperimentalHref(h));
    expect(forgotten).toEqual([]);
  });

  it("draws nothing of an experimental page until the company's settings are known", async () => {
    nav.loading = true;
    await mount();
    expect(screen.queryByText("sayfa içeriği")).toBeNull();
  });

  it.each(["/bu-hafta", "/nakit-radari", "/onay", "/kararlar", "/reports", "/baglan"])("%s stays open", async (path) => {
    nav.pathname = path;
    await mount();
    expect(screen.getByText("sayfa içeriği")).toBeTruthy();
    expect(screen.queryByTestId("closed-in-pilot-page")).toBeNull();
  });

  it("a company without focus mode still opens them, with the experimental notice", async () => {
    nav.focus = false;
    await mount();
    expect(screen.getByText("sayfa içeriği")).toBeTruthy();
    expect(screen.getByTestId("experimental-notice")).toBeTruthy();
    expect(screen.queryByTestId("closed-in-pilot-page")).toBeNull();
  });
});
