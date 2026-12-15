/** C-Suite data sources: an attached list that could not be read is said, never shown as "sektör varsayımı" on every domain. */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";

import { tr } from "@/lib/i18n/messages/tr";

const { api } = vi.hoisted(() => ({ api: { list: vi.fn() } }));
vi.mock("@/lib/api/cfo", () => ({ listJobs: async () => [{ job_id: "job-1", status: "completed", filename: "a.csv" }] }));
vi.mock("@/lib/api/datasource", async (orig) => ({
  ...(await orig<typeof import("@/lib/api/datasource")>()),
  listDataSources: (...a: unknown[]) => api.list(...a),
}));
vi.mock("@/hooks/useI18n", () => ({ useI18n: () => ({ locale: "tr", t: tr }) }));
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true, reason: null }) }));

import { DomainDataSources } from "@/components/ceo/DomainDataSources";

describe("DomainDataSources", () => {
  it("labels a domain with no attached file as an industry assumption only when the list was read", async () => {
    api.list.mockResolvedValue({ by_domain: {} });
    render(<DomainDataSources />);
    expect((await screen.findAllByText("sektör varsayımı")).length).toBeGreaterThan(0);
  });

  it.each([
    [500, "alert"],
    [403, "no-permission"],
  ])("says the list could not be read (%s) and puts no assumption label on any domain", async (status, marker) => {
    api.list.mockRejectedValue(Object.assign(new Error("x"), { status }));
    render(<DomainDataSources />);
    const notice = marker === "alert" ? await screen.findByRole("alert") : await screen.findByTestId(marker);
    expect(notice).toBeTruthy();
    expect(screen.queryByText("sektör varsayımı")).toBeNull();
    expect(screen.queryByText("gerçek veri")).toBeNull();
  });
});
