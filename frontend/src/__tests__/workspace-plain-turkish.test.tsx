/**
 * The workspace screen speaks plain Turkish to a finance owner (pilot re-audit Y10): no "Workspace", no role ids in
 * brackets, no "locale" or "CIDR", and a member's role is the name used in the invitation e-mails and pages.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { useSession } from "next-auth/react";
import { tr } from "@/lib/i18n/messages/tr";

vi.mock("@/hooks/usePlan", () => ({ usePlan: () => ({ planName: "Pilot", plan: "pilot", checkoutAvailable: false, supportContact: null, info: null, loading: false }) }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useNotifications", () => ({
  useNotificationPreferences: () => ({ data: undefined, isLoading: false }),
  useUpdatePreferences: () => ({ mutate: vi.fn(), isPending: false }),
  useTestSlack: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock("@/components/org/SizeProfileCard", () => ({ SizeProfileCard: () => null }));
vi.mock("@/components/org/MaterialityCard", () => ({ MaterialityCard: () => null }));
vi.mock("@/components/org/BriefingRecipientsCard", () => ({ BriefingRecipientsCard: () => null }));
vi.mock("@/components/org/IpAllowListCard", () => ({ IpAllowListCard: () => null }));
vi.mock("@/components/org/DeliveryStatusCard", () => ({ DeliveryStatusCard: () => null }));
vi.mock("@/lib/api/semantic", () => ({ rebuildSemantic: vi.fn() }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import WorkspaceSettingsPage from "@/app/(dashboard)/settings/workspace/page";

const fetchMock = vi.fn();
const ok = (data: unknown) => ({ ok: true, status: 200, json: async () => ({ data, error: null }) });

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockImplementation(async (url: string) => {
    if (String(url).endsWith("/org/me")) return ok({ org_id: "o", name: "Kaya Mensucat AŞ", slug: "kaya-mensucat-as", plan: "free", member_count: 2, max_members: 5, locale: "tr-TR", base_currency: "TRY", country_code: "TR", regional_packs: ["tr"] });
    if (String(url).endsWith("/org/members")) {
      return ok({ members: [
        { user_id: "u", email: "sahip@x.com", full_name: "Ece Kaya", role: "owner", is_active: true, last_login_at: null },
        { user_id: "m", email: "mm@x.com", full_name: "Mehmet Mali", role: "smmm", is_active: true, last_login_at: null },
      ] });
    }
    return ok([]);
  });
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u", email: "sahip@x.com", role: "owner", orgId: "o" }, accessToken: "tok" },
    status: "authenticated",
  } as unknown as ReturnType<typeof useSession>);
});

describe("the workspace settings screen", () => {
  it("is titled and worded in Turkish, with role names a person knows", async () => {
    render(<WorkspaceSettingsPage />);
    expect(await screen.findByRole("heading", { name: "Çalışma alanı ayarları" })).toBeInTheDocument();
    expect(await screen.findByText("Mehmet Mali")).toBeInTheDocument();
    expect(screen.getAllByText("Sahip").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Mali müşavir").length).toBeGreaterThan(0);
    const text = document.body.textContent ?? "";
    for (const leftover of [/workspace/i, /organizasyon/i, /\(owner\)/, /\(smmm\)/, /locale/i, /CIDR/, /\balert/i, /webhook/i, /semantik/i, /\bagent/i]) {
      expect(text).not.toMatch(leftover);
    }
  });

  it("keeps the technical rebuild of the company summary under an advanced disclosure", async () => {
    render(<WorkspaceSettingsPage />);
    const summary = await screen.findByText("Gelişmiş ayarlar");
    expect(summary.closest("details")).not.toBeNull();
    expect(summary.closest("details")?.hasAttribute("open")).toBe(false);
  });
});

describe("the texts the workspace screen's cards bring", () => {
  it("names no role id and no network jargon", () => {
    const cards = JSON.stringify([tr.ipAllowList, tr.scale.recipients, tr.liveRefusal]);
    expect(cards).not.toMatch(/\(owner\)|\(smmm\)|CIDR/);
  });
});
