/**
 * Pilot audit finding 12: the screens a company without that feature used to answer with a failure.
 * /smmm for an owner with no accountant profile, /risk with no data, /pilot for a non-operator, the menu
 * entry of /pilot, and /settings/alerts reading and saving the one preferences route that exists.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

const { get, put, post, del, jobs, operator } = vi.hoisted(() => ({
  get: vi.fn(), put: vi.fn(), post: vi.fn(), del: vi.fn(),
  jobs: { current: { data: [] as unknown[], isLoading: false } },
  operator: { current: false as boolean | null },
}));

vi.mock("@/lib/api/client", () => ({ apiClient: { get, put, post, delete: del } }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), useSearchParams: () => new URLSearchParams("") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/usePlatformOperator", () => ({ usePlatformOperator: () => operator.current }));
vi.mock("@/hooks/useCFO", () => ({ useJobs: () => jobs.current }));
vi.mock("@/store/companyContext", () => ({ useCompanyContextStore: () => ({ activeCFOJobId: null, orgId: "org1" }) }));
vi.mock("@/hooks/useRisk", () => {
  const idle = { load: vi.fn(), result: null, loading: false, error: null };
  return { useRiskCascadeFromJob: () => idle, useRiskCascadeFromOrg: () => idle };
});
vi.mock("@/components/smmm/SmmmTakvim", () => ({ SmmmTakvim: () => <div data-testid="takvim" /> }));
vi.mock("@/components/smmm/SmmmWorkload", () => ({ SmmmWorkload: () => <div data-testid="workload" /> }));
vi.mock("@/components/org/DeliveryStatusCard", () => ({ DeliveryStatusCard: () => null }));
vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { accessToken: "t", user: {} }, status: "authenticated" }) }));

import SmmmPage from "@/app/(dashboard)/smmm/page";
import RiskPage from "@/app/(dashboard)/risk/page";
import PilotAdminPage from "@/app/(dashboard)/pilot/page";
import AlertsSettingsPage from "@/app/(dashboard)/settings/alerts/page";
import { NAV_GROUPS } from "@/lib/nav-items";
import { visibleNavGroups } from "@/lib/nav-focus";

beforeEach(() => {
  vi.clearAllMocks();
  jobs.current = { data: [], isLoading: false };
  operator.current = false;
});

describe("/smmm without an accountant profile", () => {
  it("offers registration instead of a load failure, and does not ask for the accountant's calendar", async () => {
    get.mockRejectedValue(Object.assign(new Error("SMMM kaydı bulunamadı."), { status: 404 }));
    render(<SmmmPage />);
    expect(await screen.findByText("SMMM Olarak Kayıt Ol")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("Veri yüklenemedi");
    expect(screen.queryByTestId("takvim")).toBeNull();
    expect(screen.queryByTestId("workload")).toBeNull();
  });

  it("a 200 with registered:false is the same empty state, and the dashboard is never requested", async () => {
    get.mockResolvedValue({ data: { ok: true, registered: false, profile: null, stats: null } });
    render(<SmmmPage />);
    expect(await screen.findByText("SMMM Olarak Kayıt Ol")).toBeInTheDocument();
    expect(screen.getByText(/Henüz müşavir profili yok/)).toBeInTheDocument();
    expect(get.mock.calls.map((c) => c[0])).toEqual(["/smmm/profile"]);
  });

  it("reads the profile from the `profile` key the API wraps it in, and shows it", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/smmm/profile") {
        return { data: { ok: true, registered: true, stats: { active_clients: 1, max_clients: 50, capacity_pct: 2, analyzed_recently: 0 },
          profile: { id: "m1", unvan: "SMMM Murat Müşavir", firma_adi: "Müşavir Ofisi", vergi_no: null, oda_no: "4321", il: "Ankara", telefon: "0312 000 00 00", is_active: true } } };
      }
      return { data: { summary: { total_clients: 0, analyzed_clients: 0, needs_attention: 0, sealed_clients: 0, pending_entries: 0 }, clients: [], attention_list: [] } };
    });
    render(<SmmmPage />);
    expect(await screen.findByText(/SMMM Murat Müşavir/)).toBeInTheDocument();
    expect(screen.getByText("Ankara")).toBeInTheDocument();
    expect(screen.getByText("0312 000 00 00")).toBeInTheDocument();
    expect(screen.queryByText("SMMM Olarak Kayıt Ol")).toBeNull();
  });

  it("a role the server refuses (a viewer) is told it has no permission, and is not offered the accountant's actions", async () => {
    get.mockRejectedValue(Object.assign(new Error("Forbidden"), { status: 403 }));
    render(<SmmmPage />);
    expect(await screen.findByTestId("no-permission")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("Veri yüklenemedi");
    expect(screen.queryByText("Müşteri Ekle")).toBeNull();
    expect(get.mock.calls.map((c) => c[0])).toEqual(["/smmm/profile"]);
  });

  it("a real failure is still a failure", async () => {
    get.mockRejectedValue(Object.assign(new Error("boom"), { status: 500 }));
    render(<SmmmPage />);
    expect(await screen.findByText(/Veri yüklenemedi/)).toBeInTheDocument();
  });
});

describe("/risk with no data", () => {
  it("says there is no data and links to the upload, with no start button", () => {
    render(<RiskPage />);
    expect(screen.getByText(/Henüz şirket verisi yok/)).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("Şirket verisi mevcut");
    expect(screen.getByRole("link", { name: "Belge yükle" })).toHaveAttribute("href", "/baglan");
    expect(screen.queryByRole("button", { name: "Risk Analizini Başlat" })).toBeNull();
  });

  it("a company with a finished analysis can start it", () => {
    jobs.current = { data: [{ job_id: "j", status: "completed" }], isLoading: false };
    render(<RiskPage />);
    expect(screen.getByText(/Şirket verisi mevcut/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Risk Analizini Başlat" })).toBeEnabled();
  });
});

describe("/pilot for someone who is not an operator", () => {
  it("shows no invite button, only why", () => {
    render(<PilotAdminPage />);
    expect(screen.getByTestId("pilot-not-operator")).toBeInTheDocument();
    expect(screen.queryByText(/Davet Kodu Oluştur/)).toBeNull();
  });

  it("the menu does not offer it, and offers it to an operator", () => {
    const hrefs = (isOperator: boolean | null) =>
      visibleNavGroups(NAV_GROUPS, { hasTrPack: true, focusMode: false, isOperator }).flatMap((g) => g.items.map((i) => i.href));
    expect(hrefs(false)).not.toContain("/pilot");
    expect(hrefs(null)).not.toContain("/pilot");
    expect(hrefs(true)).toContain("/pilot");
  });
});

describe("/settings/alerts", () => {
  it("reads and saves the notification preferences the server has, and never claims a local save", async () => {
    get.mockResolvedValue({ data: { data: { slack_webhook_url: null, email_recipients: ["a@x.com", "b@x.com"], outbound_enabled: true, channels: ["dashboard"] } } });
    put.mockRejectedValue(new Error("Bu işlem için yetkiniz yok."));
    render(<AlertsSettingsPage />);
    await waitFor(() => expect(get).toHaveBeenCalledWith("/notifications/preferences"));
    expect(await screen.findByDisplayValue("a@x.com, b@x.com")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Kaydet" }));
    await waitFor(() => expect(put).toHaveBeenCalled());
    expect(put.mock.calls[0][0]).toBe("/notifications/preferences");
    expect(put.mock.calls[0][1]).toMatchObject({ email_recipients: ["a@x.com", "b@x.com"], channels: ["dashboard", "email"] });
    expect(await screen.findByText("Bu işlem için yetkiniz yok.")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("Yerel olarak kaydedildi");
  });

  it("binds the outbound checkbox to outbound_enabled and leaves the daily digest alone", async () => {
    get.mockResolvedValue({ data: { data: { email_recipients: [], outbound_enabled: false, daily_digest_enabled: true } } });
    put.mockResolvedValue({ data: {} });
    render(<AlertsSettingsPage />);
    const box = await screen.findByRole("checkbox", { name: "Giden uyarıları etkinleştir" });
    await waitFor(() => expect(box).not.toBeChecked());
    expect(box).toHaveAccessibleDescription(/kritik uyarılar da buna dahildir/);
    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "Kaydet" }));
    await waitFor(() => expect(put).toHaveBeenCalled());
    const sent = put.mock.calls[put.mock.calls.length - 1][1];
    expect(sent).toMatchObject({ outbound_enabled: true });
    expect(sent).not.toHaveProperty("daily_digest_enabled");
  });
});
