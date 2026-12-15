/** /tetikler: 403 says no permission (not "Henüz kural yok"), 200 with nothing keeps the empty text, 500 says it failed. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { useSession } from "next-auth/react";

import { getMessages } from "@/lib/i18n";

const { api } = vi.hoisted(() => ({
  api: {
    fetchTriggerMeta: vi.fn(), listTriggers: vi.fn(), listTriggerRuns: vi.fn(),
    createTrigger: vi.fn(), deleteTrigger: vi.fn(), dryRunCondition: vi.fn(), updateTrigger: vi.fn(),
  },
}));
vi.mock("@/lib/api/triggers", () => api);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import TetiklerPage from "@/app/(dashboard)/tetikler/page";

const tr = getMessages("tr");
const refused = Object.assign(new Error("forbidden"), { status: 403 });
const broken = Object.assign(new Error("Sunucu hatası"), { status: 500 });
const META = { action_kinds: [], event_kinds: [], operators: [], metrics: [], cascade_triggers: [], cooldown_default_minutes: 60 };

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u1", email: "a@b.c", role: "viewer", orgId: "org1" }, accessToken: "tok" },
    status: "authenticated",
  } as never);
  api.fetchTriggerMeta.mockResolvedValue(META);
});

describe("/tetikler", () => {
  it("403 says no permission, not 'no rules' or 'no log'", async () => {
    api.listTriggers.mockRejectedValue(refused);
    api.listTriggerRuns.mockRejectedValue(refused);
    render(<TetiklerPage />);
    await waitFor(() => expect(screen.getAllByTestId("no-permission")).toHaveLength(2));
    expect(screen.queryByText(tr.tetikler.rulesEmpty)).toBeNull();
    expect(screen.queryByText(tr.tetikler.logEmpty)).toBeNull();
    expect(screen.getByText(tr.tetikler.rulesHeadingNoCount)).toBeTruthy();       // no "Kurallar (0)": the count is unknown
    expect(screen.queryByText(/Kurallar \(0\)/)).toBeNull();
  });
  it("200 with nothing shows the empty texts", async () => {
    api.listTriggers.mockResolvedValue([]);
    api.listTriggerRuns.mockResolvedValue([]);
    render(<TetiklerPage />);
    expect(await screen.findByText(tr.tetikler.rulesEmpty)).toBeTruthy();
    expect(screen.getByText(tr.tetikler.logEmpty)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
  it("500 shows the failure text", async () => {
    api.listTriggers.mockRejectedValue(broken);
    api.listTriggerRuns.mockRejectedValue(broken);
    render(<TetiklerPage />);
    expect((await screen.findAllByText("Sunucu hatası")).length).toBeGreaterThan(0);
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
});
