/** Pilot rehearsal 7, finding 5: in the pilot the company-settings page draws nothing that speaks of sending (Slack, alert e-mail, the
 * Monday bulletin's recipients) and offers no foreign languages; with the pilot menu off, they are all there. */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { useSession } from "next-auth/react";

const org = vi.hoisted(() => ({ focusMode: true }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({ focusMode: org.focusMode, refresh: vi.fn(), loading: false, org: null, profileDefaults: null, hasTrPack: true, sizeProfile: null }),
}));
vi.mock("@/hooks/usePlan", () => ({ usePlan: () => ({ planName: "Pilot", plan: "pilot", checkoutAvailable: false, supportContact: null, info: null, loading: false }) }));
vi.mock("@/hooks/useNotifications", () => ({
  useNotificationPreferences: () => ({ data: undefined, isLoading: false }),
  useUpdatePreferences: () => ({ mutate: vi.fn(), isPending: false }),
  useTestSlack: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock("@/components/org/SizeProfileCard", () => ({ SizeProfileCard: () => null }));
vi.mock("@/components/org/MaterialityCard", () => ({ MaterialityCard: () => null }));
vi.mock("@/components/org/BriefingRecipientsCard", () => ({ BriefingRecipientsCard: () => <p>bülten alıcıları kartı</p> }));
vi.mock("@/components/org/IpAllowListCard", () => ({ IpAllowListCard: () => null }));
vi.mock("@/components/org/DeliveryStatusCard", () => ({ DeliveryStatusCard: () => <p>gönderim durumu kartı</p> }));
vi.mock("@/lib/api/semantic", () => ({ rebuildSemantic: vi.fn() }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import WorkspaceSettingsPage from "@/app/(dashboard)/settings/workspace/page";

const ok = (data: unknown) => ({ ok: true, status: 200, json: async () => ({ data, error: null }) });

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (String(url).endsWith("/org/me")) return ok({ id: "o", name: "Deniz", slug: "d", plan: "free", member_count: 1, max_members: 5, locale: "tr-TR", base_currency: "TRY", country_code: "TR", regional_packs: ["tr"] });
    if (String(url).endsWith("/org/members")) return ok({ members: [] });
    if (String(url).endsWith("/org/invites")) return ok([]);
    return ok({});
  }));
  vi.mocked(useSession).mockReturnValue({ data: { user: { id: "u", email: "o@x.com", role: "owner", orgId: "o" }, accessToken: "tok" }, status: "authenticated" } as unknown as ReturnType<typeof useSession>);
});

describe("company settings in the pilot", () => {
  it("draws no Slack, alert e-mail, bulletin recipients or delivery card, and no foreign language", async () => {
    org.focusMode = true;
    render(<WorkspaceSettingsPage />);
    await screen.findByLabelText("Dil ve sayı biçimi");
    expect(screen.queryByText(/Slack bağlantı adresi/)).toBeNull();
    expect(screen.queryByText("bülten alıcıları kartı")).toBeNull();
    expect(screen.queryByText("gönderim durumu kartı")).toBeNull();
    expect(screen.queryByRole("option", { name: "English (US)" })).toBeNull();
    expect(screen.queryByRole("option", { name: "Deutsch" })).toBeNull();
    expect(screen.getByRole("option", { name: "Türkçe" })).toBeTruthy();
    expect(document.body.textContent).not.toContain("bağlantıyla açılmaya devam eder");
  });

  it("with the pilot menu off, the sending settings are there as before", async () => {
    org.focusMode = false;
    render(<WorkspaceSettingsPage />);
    await screen.findByLabelText("Dil ve sayı biçimi");
    expect(await screen.findByText("bülten alıcıları kartı")).toBeTruthy();
    expect(screen.getByRole("option", { name: "English (US)" })).toBeTruthy();
  });
});
