/** Signing up: the session exists before the workspace does, and `/org/me` is not asked until it does. */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

let pathname: string | null = "/auth/register";
let orgId: string | null = null;
const get = vi.fn();

vi.mock("next/navigation", () => ({ usePathname: () => pathname }));
vi.mock("next-auth/react", () => ({
  useSession: () => ({ data: { user: { orgId } }, status: "authenticated" }),
}));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: (...a: unknown[]) => get(...a) } }));

import { noCompanyYetOnAuthPage, useOrgSettings } from "@/hooks/useOrgSettings";

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

beforeEach(() => {
  pathname = "/auth/register";
  orgId = null;
  get.mockReset();
  get.mockResolvedValue({ data: { data: { org_id: "o1", name: "Org" } } });
});

describe("useOrgSettings before a workspace exists", () => {
  it("asks no question on the register page for a session with no company", async () => {
    const { result } = renderHook(() => useOrgSettings(), { wrapper });
    await new Promise((r) => setTimeout(r, 20));
    expect(get).not.toHaveBeenCalled();
    expect(result.current.org).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it("asks once the session carries a company", async () => {
    orgId = "o1";
    const { result } = renderHook(() => useOrgSettings(), { wrapper });
    await waitFor(() => expect(result.current.org?.org_id).toBe("o1"));
    expect(get).toHaveBeenCalledWith("/org/me");
  });

  it("asks nothing on the setup page for a session with no company (every such request answered 400)", async () => {
    pathname = "/baslangic";
    renderHook(() => useOrgSettings(), { wrapper });
    await new Promise((r) => setTimeout(r, 20));
    expect(get).not.toHaveBeenCalled();
  });

  it("asks on the setup page once the session carries the company", async () => {
    pathname = "/baslangic";
    orgId = "o1";
    renderHook(() => useOrgSettings(), { wrapper });
    await waitFor(() => expect(get).toHaveBeenCalledTimes(1));
  });

  it("keeps asking on every other page, so nothing else changes", async () => {
    pathname = "/nakit-radari";
    renderHook(() => useOrgSettings(), { wrapper });
    await waitFor(() => expect(get).toHaveBeenCalledTimes(1));
  });

  it("names exactly the auth pages without a company", () => {
    expect(noCompanyYetOnAuthPage("/auth/register", null)).toBe(true);
    expect(noCompanyYetOnAuthPage("/auth/login", undefined)).toBe(true);
    expect(noCompanyYetOnAuthPage("/auth/register", "o1")).toBe(false);
    expect(noCompanyYetOnAuthPage("/baslangic", null)).toBe(false);
    expect(noCompanyYetOnAuthPage(null, null)).toBe(false);
  });
});
