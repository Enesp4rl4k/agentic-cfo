/** /intelligence: 403 says no permission (not the empty state), 200 with nothing keeps it, 500 says it failed. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";

import { getMessages } from "@/lib/i18n";

const { api, sem } = vi.hoisted(() => ({
  api: { get: vi.fn() },
  sem: { getSemanticMe: vi.fn(), getLiveDataStatus: vi.fn() },
}));
vi.mock("@/lib/api/client", () => ({ apiClient: api }));
vi.mock("@/lib/api/semantic", async (orig) => ({ ...(await orig<object>()), ...sem }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "o", name: "T", locale: "tr-TR", base_currency: "TRY", base_currency_confirmed: true, effective_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, locale: "tr-TR",
  }),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("") }));
vi.mock("@/hooks/useCompanyContext", () => ({ useActiveCFOJob: () => null, useContextRefused: () => false }));

import IntelligencePage from "@/app/(dashboard)/intelligence/page";

const tr = getMessages("tr");
const refused = Object.assign(new Error("forbidden"), { status: 403 });
const broken = Object.assign(new Error("boom"), { status: 500 });

beforeEach(() => {
  vi.clearAllMocks();
  sem.getLiveDataStatus.mockResolvedValue(null);
});

describe("intelligence page", () => {
  it("403 says no permission, not the empty state", async () => {
    sem.getSemanticMe.mockRejectedValue(refused);
    render(<IntelligencePage />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.intelligence.empty.heading)).toBeNull();
    expect(screen.queryByText(/TEMEL YOK/i)).toBeNull();      // "no basis" is not claimed for data the role may not read
  });
  it("200 with nothing shows the empty state", async () => {
    sem.getSemanticMe.mockResolvedValue({ snapshot: null, catalog: [], period_key: "2026-12" });
    render(<IntelligencePage />);
    expect(await screen.findByText(tr.intelligence.empty.heading)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
  it("500 shows the failure text", async () => {
    sem.getSemanticMe.mockRejectedValue(broken);
    render(<IntelligencePage />);
    expect((await screen.findByRole("alert")).textContent).toBe(tr.roleGate.loadFailed);
    expect(screen.queryByText(tr.intelligence.empty.heading)).toBeNull();
  });
});
