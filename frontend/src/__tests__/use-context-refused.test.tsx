/** useContextRefused: true only for a 403 on the context summary (a 500 or a 200 is not "no permission"). */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { api } = vi.hoisted(() => ({ api: { getContextSummary: vi.fn(), getCompanyContext: vi.fn(), resetCompanyContext: vi.fn() } }));
vi.mock("@/lib/api/context", () => api);

import { useContextRefused } from "@/hooks/useCompanyContext";

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
);

beforeEach(() => vi.clearAllMocks());

describe("useContextRefused", () => {
  it("is true after a 403", async () => {
    api.getContextSummary.mockRejectedValue(Object.assign(new Error("forbidden"), { status: 403 }));
    const { result } = renderHook(() => useContextRefused(), { wrapper });
    await waitFor(() => expect(result.current).toBe(true));
    expect(api.getContextSummary).toHaveBeenCalledTimes(1);   // a refusal is not asked again
  });
  it("is false after a 200", async () => {
    api.getContextSummary.mockResolvedValue({ active_jobs: {} });
    const { result } = renderHook(() => useContextRefused(), { wrapper });
    await waitFor(() => expect(api.getContextSummary).toHaveBeenCalled());
    expect(result.current).toBe(false);
  });
});
