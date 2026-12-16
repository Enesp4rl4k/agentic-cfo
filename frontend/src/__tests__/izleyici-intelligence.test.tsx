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
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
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

describe("intelligence page: only what exists, in Turkish", () => {
  const snapshot = {
    snapshot: {
      metrics: [
        { metric_id: "finance.revenue", value: 354_055_000, unit: "cents", confidence: 0.9, currency: "TRY" },
        { metric_id: "finance.gross_margin", value: 0.88, unit: "ratio", confidence: 0.9 },
        { metric_id: "finance.something_new", value: 12, unit: "count", confidence: 0.5 },
        { metric_id: "finance.ebitda", value: 17_803, unit: "cents", confidence: 0.5 },
      ],
    },
    catalog: [],
    period_key: "2026-12",
  };

  it("asks for no per-analysis risk-indicator route (there is none: it answered 404)", async () => {
    sem.getSemanticMe.mockResolvedValue(snapshot);
    render(<IntelligencePage />);
    await screen.findByText("Gelir");
    expect(api.get).not.toHaveBeenCalled();
  });

  it("names every indicator in Turkish, shows no key such as finance.revenue and guesses no currency", async () => {
    sem.getSemanticMe.mockResolvedValue(snapshot);
    const { container } = render(<IntelligencePage />);
    await screen.findByText("Gelir");
    const text = container.textContent ?? "";
    expect(text).not.toMatch(/finance\.|growth\.|people\.|Revenue|Gross Margin|Net Margin|Ebitda/);
    expect(screen.getByText("Brüt marj")).toBeInTheDocument();
    expect(screen.getByText("Diğer gösterge")).toBeInTheDocument(); // an indicator with no Turkish name is not shown by its key
    expect(screen.getByText("₺3.540.550")).toBeInTheDocument(); // its own currency
    expect(screen.getByText(/^178 \(para birimi bilinmiyor\)$/)).toBeInTheDocument(); // none stated: no lira sign
  });
});
