/** /sensitivity: 403 says no permission (not "run the analysis first"), 200 with nothing keeps that text, 500 says it failed. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { getMessages } from "@/lib/i18n";

const { api } = vi.hoisted(() => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/api/client", () => ({ apiClient: api }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "o", name: "T", locale: "tr-TR", base_currency: "TRY", base_currency_confirmed: true, effective_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, locale: "tr-TR",
  }),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=job-1") }));
vi.mock("@/hooks/useCompanyContext", () => ({ useActiveCFOJob: () => null, useContextRefused: () => false }));

import SensitivityPage from "@/app/(dashboard)/sensitivity/page";

const tr = getMessages("tr");
const refused = Object.assign(new Error("forbidden"), { status: 403 });
const broken = Object.assign(new Error("boom"), { status: 500 });
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

beforeEach(() => vi.clearAllMocks());

describe("sensitivity page", () => {
  it("403 says no permission, not 'run the analysis first'", async () => {
    api.get.mockRejectedValue(refused);
    wrap(<SensitivityPage />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.sensitivity.needAnalysis)).toBeNull();
  });
  it("200 with no variables keeps the 'run the analysis first' text", async () => {
    api.get.mockResolvedValue({ data: { data: { variables: [] } } });
    wrap(<SensitivityPage />);
    expect(await screen.findByText(tr.sensitivity.needAnalysis)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
  it("500 shows the failure text", async () => {
    api.get.mockRejectedValue(broken);
    wrap(<SensitivityPage />);
    expect((await screen.findByRole("alert", {}, { timeout: 4000 })).textContent).toBe(tr.roleGate.loadFailed);
    expect(screen.queryByText(tr.sensitivity.needAnalysis)).toBeNull();
  });
});
