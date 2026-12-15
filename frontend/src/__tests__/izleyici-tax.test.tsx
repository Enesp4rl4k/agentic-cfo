/** /tax: 403 says no permission (not "no data"), 200 with nothing keeps the empty state, 500 says it failed. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { getMessages } from "@/lib/i18n";

const { dash } = vi.hoisted(() => ({
  dash: { result: { data: undefined as unknown, isLoading: false, isError: false, error: null as unknown } },
}));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "o", name: "T", locale: "tr-TR", base_currency: "TRY", base_currency_confirmed: true, effective_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, locale: "tr-TR",
  }),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=job-1") }));
vi.mock("@/hooks/useCFO", () => ({ useDashboard: () => dash.result }));

import TaxPage from "@/app/(dashboard)/tax/page";

const tr = getMessages("tr");
const refused = Object.assign(new Error("forbidden"), { status: 403 });
const broken = Object.assign(new Error("boom"), { status: 500 });
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

beforeEach(() => {
  dash.result = { data: undefined, isLoading: false, isError: false, error: null };
});

describe("tax page", () => {
  it("403 says no permission, not 'no data'", () => {
    dash.result = { data: undefined, isLoading: false, isError: true, error: refused };
    wrap(<TaxPage />);
    expect(screen.getByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.tax.empty.heading)).toBeNull();
  });
  it("200 with nothing keeps the empty state", () => {
    wrap(<TaxPage />);
    expect(screen.getByText(tr.tax.empty.heading)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
  it("500 shows the failure text", () => {
    dash.result = { data: undefined, isLoading: false, isError: true, error: broken };
    wrap(<TaxPage />);
    expect(screen.getByRole("alert").textContent).toBe(tr.roleGate.loadFailed);
    expect(screen.queryByText(tr.tax.empty.heading)).toBeNull();
  });
});
