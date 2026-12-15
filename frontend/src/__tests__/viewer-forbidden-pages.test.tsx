/**
 * What a role the server refuses (a viewer) is told on the screens a browser sweep found answering a 403 with a failure
 * text or a blank: the standard no-permission sentence, never "okunamadı". A 500 on the same screen is still a failure.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { efatura, digest, backtest, kurum } = vi.hoisted(() => ({
  efatura: { fetchEFaturaStatus: vi.fn(), syncEFatura: vi.fn() },
  digest: { getDigest: vi.fn() },
  backtest: { getRadarBacktest: vi.fn() },
  kurum: { getInstitutionalizationIndex: vi.fn(), getInstitutionalizationHistory: vi.fn(), recomputeInstitutionalizationIndex: vi.fn() },
}));
vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { user: { role: "viewer" } } }) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/api/efatura", () => efatura);
vi.mock("@/lib/api/decisionHistory", async (orig) => ({ ...(await orig<typeof import("@/lib/api/decisionHistory")>()), getDigest: digest.getDigest }));
vi.mock("@/lib/api/pilot", async (orig) => ({ ...(await orig<typeof import("@/lib/api/pilot")>()), getRadarBacktest: backtest.getRadarBacktest }));
vi.mock("@/lib/api/institutionalization", () => kurum);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { EFaturaCard } from "@/components/integrations/EFaturaCard";
import { DecisionDigest } from "@/components/decisions/DecisionDigest";
import { ForecastScorecard } from "@/components/radar/ForecastScorecard";
import KurumsallasmaPage from "@/app/(dashboard)/kurumsallasma/page";

const refused = Object.assign(new Error("Forbidden"), { status: 403 });
const broken = Object.assign(new Error("boom"), { status: 500 });
const wrap = (ui: React.ReactElement) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);
const NO_PERMISSION = "Bu bölümü görme yetkiniz yok — rolünüz: İzleyici";

beforeEach(() => vi.clearAllMocks());

describe("GİB e-Fatura card", () => {
  it("403 -> the permission sentence, not 'durumu okunamadı'", async () => {
    efatura.fetchEFaturaStatus.mockRejectedValue(refused);
    render(<EFaturaCard />);
    expect((await screen.findByTestId("no-permission")).textContent).toBe(NO_PERMISSION);
    expect(screen.queryByText(/okunamadı/)).toBeNull();
  });
  it("500 -> the failure text", async () => {
    efatura.fetchEFaturaStatus.mockRejectedValue(broken);
    render(<EFaturaCard />);
    expect(await screen.findByText(/GİB bağlantı durumu okunamadı/)).toBeInTheDocument();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
});

describe("decision digest", () => {
  it("403 -> the permission sentence; 500 -> the failure text", async () => {
    digest.getDigest.mockRejectedValue(refused);
    const first = wrap(<DecisionDigest />);
    expect((await screen.findByTestId("no-permission")).textContent).toBe(NO_PERMISSION);
    expect(screen.queryByText("Karar geçmişi okunamadı.")).toBeNull();
    first.unmount();
    digest.getDigest.mockRejectedValue(broken);
    wrap(<DecisionDigest />);
    expect(await screen.findByText("Karar geçmişi okunamadı.")).toBeInTheDocument();
  });
});

describe("forecast scorecard", () => {
  it("403 -> the permission sentence; 500 -> the failure text", async () => {
    backtest.getRadarBacktest.mockRejectedValue(refused);
    const first = wrap(<ForecastScorecard />);
    expect((await screen.findByTestId("no-permission")).textContent).toBe(NO_PERMISSION);
    expect(screen.queryByText(/okunamadı/)).toBeNull();
    first.unmount();
    backtest.getRadarBacktest.mockRejectedValue(broken);
    wrap(<ForecastScorecard />);
    expect(await screen.findByText(/okunamadı/)).toBeInTheDocument();
  });
});

describe("/kurumsallasma", () => {
  it("403 -> the permission sentence and no recompute button that would be refused", async () => {
    kurum.getInstitutionalizationIndex.mockRejectedValue(refused);
    kurum.getInstitutionalizationHistory.mockRejectedValue(refused);
    render(<KurumsallasmaPage />);
    expect((await screen.findByTestId("no-permission")).textContent).toBe(NO_PERMISSION);
    expect(screen.queryByRole("button", { name: /Yeniden hesapla/ })).toBeNull();
  });
  it("500 -> the failure text, and the button stays", async () => {
    kurum.getInstitutionalizationIndex.mockRejectedValue(broken);
    kurum.getInstitutionalizationHistory.mockRejectedValue(broken);
    render(<KurumsallasmaPage />);
    await waitFor(() => expect(screen.getByText("boom")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: /Yeniden hesapla/ })).toBeInTheDocument();
  });
});
