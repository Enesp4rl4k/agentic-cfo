/**
 * One door for documents: the menu offers "Belgeler" (/baglan) only, plain /upload leads there, and the accountant's
 * `/upload?client=` keeps its own page (the file has to carry the client it is for).
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { state, replace } = vi.hoisted(() => ({ state: { search: "" }, replace: vi.fn() }));

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace }), useSearchParams: () => new URLSearchParams(state.search) }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true, reason: null }) }));
vi.mock("@/components/upload/MultiBatchUpload", () => ({ MultiBatchUpload: () => null }));
vi.mock("@/components/demo/QuickDemoBanner", () => ({ QuickDemoBanner: () => null }));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn().mockResolvedValue({ data: { clients: [] } }) } }));
vi.mock("@/lib/api/cfo", () => ({ getJobStatus: vi.fn() }));
vi.mock("@/lib/api/data_quality", () => ({ validateAndUpload: vi.fn(), acceptColumnMapping: vi.fn() }));
vi.mock("@/lib/api/veri", () => ({ yuklemeHakki: vi.fn().mockResolvedValue(null) }));

import UploadPage from "@/app/(dashboard)/upload/page";
import { NAV_GROUPS } from "@/lib/nav-items";
import { FOCUS_HREFS } from "@/lib/nav-focus";

const page = () => render(<QueryClientProvider client={new QueryClient()}><UploadPage /></QueryClientProvider>);

beforeEach(() => { replace.mockReset(); state.search = ""; });

describe("/upload", () => {
  it("leads to /baglan when no client is named, and draws nothing meanwhile", () => {
    const { container } = page();
    expect(replace).toHaveBeenCalledWith("/baglan");
    expect(container.textContent).toBe("");
  });

  it("stays the accountant's page with ?client=", () => {
    state.search = "client=c-1";
    const { container } = page();
    expect(replace).not.toHaveBeenCalled();
    expect(container.textContent).not.toBe("");
  });
});

describe("the menu", () => {
  const hrefs = NAV_GROUPS.flatMap((g) => g.items.map((i) => i.href));

  it("has one door for documents, /baglan, and no /upload entry", () => {
    expect(hrefs.filter((h) => h === "/baglan")).toHaveLength(1);
    expect(hrefs).not.toContain("/upload");
    expect(FOCUS_HREFS.has("/upload")).toBe(false);
  });
});
