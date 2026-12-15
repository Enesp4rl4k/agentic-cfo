/** /tr-vertical: 403 on the job list says no permission (not "Tamamlanmış iş yok"), 200 with nothing keeps it, 500 says it failed. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { useSession } from "next-auth/react";

import { getMessages } from "@/lib/i18n";

const { cfo } = vi.hoisted(() => ({ cfo: { listJobs: vi.fn() } }));
vi.mock("@/lib/api/cfo", () => cfo);
vi.mock("@/lib/api/muhasebe", () => ({
  runTrVertical: vi.fn(), downloadTrBoardDeck: vi.fn(), hasApprovedJournal: vi.fn().mockResolvedValue(false),
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import TrVerticalPage from "@/app/(dashboard)/tr-vertical/page";
import { hasApprovedJournal } from "@/lib/api/muhasebe";

const tr = getMessages("tr");
const refused = Object.assign(new Error("forbidden"), { status: 403 });
const broken = Object.assign(new Error("Sunucu hatası"), { status: 500 });

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u1", email: "a@b.c", role: "viewer", orgId: "org1" }, accessToken: "tok" },
    status: "authenticated",
  } as never);
});

describe("/tr-vertical", () => {
  it("403 says no permission, not 'no completed jobs'", async () => {
    cfo.listJobs.mockRejectedValue(refused);
    render(<TrVerticalPage />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.trVertical.noJobs)).toBeNull();
  });
  it("200 with nothing shows the empty option", async () => {
    cfo.listJobs.mockResolvedValue([]);
    render(<TrVerticalPage />);
    await waitFor(() => expect(screen.getByText(tr.trVertical.noJobs)).toBeTruthy());
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
  it("500 shows the failure text", async () => {
    cfo.listJobs.mockRejectedValue(broken);
    render(<TrVerticalPage />);
    expect(await screen.findByText("Sunucu hatası")).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
  it("a refused journal check (403) says no permission, never 'no journal' (the sealed-packet cards stay hidden)", async () => {
    cfo.listJobs.mockResolvedValue([{ job_id: "j1", status: "completed", filename: "a.csv" }]);
    vi.mocked(hasApprovedJournal).mockRejectedValueOnce(refused);
    render(<TrVerticalPage />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.trVertical.journalCheckFailed)).toBeNull();
  });
  it("a failed journal check (500) says it could not be checked", async () => {
    cfo.listJobs.mockResolvedValue([{ job_id: "j1", status: "completed", filename: "a.csv" }]);
    vi.mocked(hasApprovedJournal).mockRejectedValueOnce(broken);
    render(<TrVerticalPage />);
    expect(await screen.findByText(tr.trVertical.journalCheckFailed)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
});
