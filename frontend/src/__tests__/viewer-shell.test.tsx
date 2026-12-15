/**
 * A read-only member (viewer) is admitted to a short list of GET routes; every other one answers 403.
 * The app shell, and the pages a viewer is shown, must not ask for the others (and retry them): this renders
 * them for a viewer, records every request that leaves the browser (axios and fetch) and checks the paths
 * against `VIEWER_READ_ROUTES`. For a writer the same render does ask for more, so the check is not vacuous.
 * The list itself is pinned to the backend's by `backend/tests/test_viewer_read_only.py`.
 */
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useSession } from "next-auth/react";

import { apiClient } from "@/lib/api/client";
import { shouldRetryQuery } from "@/lib/query-retry";
import { VIEWER_READ_ROUTES } from "@/lib/viewer-routes";

vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("@/components/ui/agent-chat-panel", () => ({ AgentChatPanel: () => null }));

import DashboardLayout from "@/app/(dashboard)/layout";
import BuHaftaPage from "@/app/(dashboard)/bu-hafta/page";
import BultenPage from "@/app/(dashboard)/bulten/page";
import OnayPage from "@/app/(dashboard)/onay/page";
import BaglanPage from "@/app/(dashboard)/baglan/page";

let seen: string[] = [];
const realAdapter = apiClient.defaults.adapter;

function asRole(role: string) {
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u1", email: "a@b.c", role, orgId: "org1" }, accessToken: "tok" },
    status: "authenticated",
  } as never);
}

beforeEach(() => {
  seen = [];
  apiClient.defaults.adapter = async (config) => {
    const path = new URL(`${String(config.baseURL).replace(/\/$/, "")}/${String(config.url).replace(/^\//, "")}`).pathname;
    seen.push(path);
    if (path.endsWith("/privacy/notices")) {
      return { data: { data: { must_accept: false } }, status: 200, statusText: "OK", headers: {}, config };
    }
    throw Object.assign(new Error("not found"), { response: { status: 404, data: {} }, config });
  };
  vi.stubGlobal("fetch", vi.fn(async (input: unknown) => {
    seen.push(new URL(String(input)).pathname);
    return { ok: false, status: 404, json: async () => ({}) };
  }));
});
afterEach(() => {
  apiClient.defaults.adapter = realAdapter;
  vi.unstubAllGlobals();
});

function mount(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: shouldRetryQuery, retryDelay: 0 } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}
const api = () => [...new Set(seen.filter((p) => p.startsWith("/api/v1/")))].sort();

describe("what a viewer's screens ask for", () => {
  it.each([
    ["the app shell", <DashboardLayout key="s"><p>child</p></DashboardLayout>],
    ["/bu-hafta", <BuHaftaPage key="b" />],
    ["/bulten", <BultenPage key="u" />],
    ["/onay", <OnayPage key="o" />],
    ["/baglan", <BaglanPage key="g" />],
  ])("%s asks only for allowlisted routes", async (_name, ui) => {
    asRole("viewer");
    mount(ui);
    await waitFor(() => expect(api().length).toBeGreaterThan(0));
    await new Promise((r) => setTimeout(r, 300)); // a refused query would be retried within this
    const allowed = new Set(VIEWER_READ_ROUTES);
    expect(api().filter((p) => !allowed.has(p))).toEqual([]);
  });

  it("the same shell asks for more when the role is a writer", async () => {
    asRole("owner");
    mount(<DashboardLayout><p>child</p></DashboardLayout>);
    await waitFor(() => expect(api().some((p) => p.endsWith("/billing/subscription")), JSON.stringify(seen)).toBe(true));
    expect(api().some((p) => p.endsWith("/jobs"))).toBe(true);
  });
});

describe("shared query client retry", () => {
  it("never retries a 401 or 403, retries a failure once", () => {
    expect(shouldRetryQuery(0, { status: 403 })).toBe(false);
    expect(shouldRetryQuery(0, { status: 401 })).toBe(false);
    expect(shouldRetryQuery(0, { status: 500 })).toBe(true);
    expect(shouldRetryQuery(0, new Error("network"))).toBe(true);
    expect(shouldRetryQuery(1, { status: 500 })).toBe(false);
  });
});
