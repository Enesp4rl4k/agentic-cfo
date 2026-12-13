import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";

const api = {
  getRadarBacktest: vi.fn(),
  getBriefingAnswerTotals: vi.fn(),
  getPilotStatus: vi.fn(),
  listPilotInvites: vi.fn(),
  listPilotFeedback: vi.fn(),
  getFeedbackSummary: vi.fn(),
  sendPilotInvite: vi.fn(),
  revokePilotInvite: vi.fn(),
};

vi.mock("@/lib/api/pilot", () => ({
  getRadarBacktest: (...a: unknown[]) => api.getRadarBacktest(...a),
  getBriefingAnswerTotals: (...a: unknown[]) => api.getBriefingAnswerTotals(...a),
  getPilotStatus: (...a: unknown[]) => api.getPilotStatus(...a),
  listPilotInvites: (...a: unknown[]) => api.listPilotInvites(...a),
  listPilotFeedback: (...a: unknown[]) => api.listPilotFeedback(...a),
  getFeedbackSummary: (...a: unknown[]) => api.getFeedbackSummary(...a),
  sendPilotInvite: (...a: unknown[]) => api.sendPilotInvite(...a),
  revokePilotInvite: (...a: unknown[]) => api.revokePilotInvite(...a),
}));

vi.mock("@/hooks/usePlatformOperator", () => ({ usePlatformOperator: () => true }));

let orgId: string | null = "org1";
vi.mock("next-auth/react", () => ({
  useSession: () => ({
    data: { accessToken: "fake-jwt", user: { name: "Admin", orgId } },
    status: "authenticated",
  }),
}));

vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: "tr-TR", base_currency: "TRY" },
    loading: false,
    error: null,
    refresh: () => {},
    hasTrPack: true,
    focusMode: false,
    baseCurrency: "TRY",
    locale: "tr-TR",
  }),
}));

import PilotAdminPage from "@/app/(dashboard)/pilot/page";

const BACKTEST = {
  org_id: "org1",
  target_date: "2025-02-28",
  lookback_weeks: 4,
  projected_end_balance_cents: 100_000_00,
  actual_proven_balance_cents: 102_000_00,
  actual_proven_balance_as_of: "2025-02-28",
  variance_cents: 2_000_00,
  variance_pct: 2.0,
  accuracy_tier: "HIGH",
  summary: "Radar tahmini fiili defter bakiyesinden %2.0 saptı (Yüksek doğruluk).",
};

const ANSWERS = {
  answered_count: 10,
  organisations_answering: 3,
  adopted_count: 8,
  deferred_count: 1,
  dismissed_count: 1,
  adoption_rate_pct: 80.0,
  dismissal_rate_pct: 10.0,
};

describe("Pilot operator page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    orgId = "org1";
    global.fetch = vi.fn() as unknown as typeof fetch;
    api.listPilotInvites.mockResolvedValue([]);
    api.listPilotFeedback.mockResolvedValue([]);
    api.getFeedbackSummary.mockResolvedValue(null);
    api.getPilotStatus.mockResolvedValue({ registration_mode: "invite_only", current_users: 10, available_invites: 2 });
    api.getBriefingAnswerTotals.mockResolvedValue({ ...ANSWERS, answered_count: 0 });
    api.getRadarBacktest.mockResolvedValue(BACKTEST);
  });

  it("renders the radar backtest and the owners' briefing answers", async () => {
    api.getBriefingAnswerTotals.mockResolvedValue(ANSWERS);
    render(<PilotAdminPage />);
    await waitFor(() => {
      expect(screen.getByText("4 Haftalık Nakit Radarı Backtesti")).toBeInTheDocument();
      expect(screen.getByText("Pazartesi bültenine verilen yanıtlar")).toBeInTheDocument();
      expect(screen.getByText("80.0%")).toBeInTheDocument();
      expect(screen.getByText("10.0%")).toBeInTheDocument();
      expect(screen.getByText("Yüksek Doğruluk (≤ %10 sapma)")).toBeInTheDocument();
    });
  });

  it("shows no empty answers panel when nobody has answered yet", async () => {
    render(<PilotAdminPage />);
    await waitFor(() => expect(api.getBriefingAnswerTotals).toHaveBeenCalled());
    expect(screen.queryByText("Pazartesi bültenine verilen yanıtlar")).toBeNull();
  });

  it("reads everything through the signed-in client: no bare fetch, so no unauthenticated call", async () => {
    render(<PilotAdminPage />);
    await waitFor(() => expect(api.getPilotStatus).toHaveBeenCalled());
    expect(global.fetch).not.toHaveBeenCalled();
  });

  it("does not ask for a forecast scorecard when the operator has no company of their own", async () => {
    orgId = null;
    render(<PilotAdminPage />);
    await waitFor(() => expect(api.listPilotInvites).toHaveBeenCalled());
    expect(api.getRadarBacktest).not.toHaveBeenCalled();
    expect(screen.getByRole("heading", { name: "Pilot programı" })).toBeInTheDocument();
  });

  it("says what the page is for in plain Turkish", async () => {
    render(<PilotAdminPage />);
    expect(await screen.findByText("Pilot şirketleri davet edin, onların size yazdıklarını okuyun")).toBeInTheDocument();
  });

  describe("invite form", () => {
    const submit = () => screen.getByRole("button", { name: "Daveti gönder" });

    it("needs the owner's e-mail and a real company name; a blank name is not one", async () => {
      render(<PilotAdminPage />);
      const email = await screen.findByLabelText("Sahibinin e-posta adresi");
      const company = screen.getByLabelText("Şirket adı");
      expect(submit()).toBeDisabled();
      fireEvent.change(email, { target: { value: "sahip@yeni.com" } });
      fireEvent.change(company, { target: { value: "    " } });
      expect(submit()).toBeDisabled();
      fireEvent.change(company, { target: { value: "  Kaya Mensucat A.Ş. " } });
      expect(submit()).toBeEnabled();
    });

    it("sends the company name in its own field and the note separately (optional)", async () => {
      api.sendPilotInvite.mockResolvedValue({
        email: "sahip@yeni.com",
        company_name: "Kaya Mensucat A.Ş.",
        mail_notice: "Geliştirme modu: e-posta gönderilmedi, yalnızca kaydedildi.",
      });
      render(<PilotAdminPage />);
      fireEvent.change(await screen.findByLabelText("Sahibinin e-posta adresi"), { target: { value: "sahip@yeni.com" } });
      fireEvent.change(screen.getByLabelText("Şirket adı"), { target: { value: "Kaya Mensucat A.Ş." } });
      fireEvent.click(submit());
      await waitFor(() =>
        expect(api.sendPilotInvite).toHaveBeenCalledWith({ email: "sahip@yeni.com", companyName: "Kaya Mensucat A.Ş.", note: "" }),
      );
      expect(await screen.findByText(/Davet sahip@yeni\.com adresine gönderildi\./)).toBeInTheDocument();
      expect(screen.getByText(/Geliştirme modu/)).toBeInTheDocument();
    });

    it("shows the server's refusal and keeps what was typed", async () => {
      api.sendPilotInvite.mockRejectedValue(new Error("E-posta gönderimi yapılandırılmamış; davet iletilemedi. Davet oluşturulmadı."));
      render(<PilotAdminPage />);
      fireEvent.change(await screen.findByLabelText("Sahibinin e-posta adresi"), { target: { value: "sahip@yeni.com" } });
      fireEvent.change(screen.getByLabelText("Şirket adı"), { target: { value: "Yeni A.Ş." } });
      fireEvent.click(submit());
      expect(await screen.findByRole("alert")).toHaveTextContent("Davet oluşturulmadı.");
      expect(screen.getByLabelText("Şirket adı")).toHaveValue("Yeni A.Ş.");
    });
  });
});
