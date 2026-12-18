/**
 * Başlangıç: the organisation's currency is derived from the ledger's rows. A page opened while the first analysis
 * is still running reads it before any row exists (`effective_currency: null`); once an analysis has completed the
 * page must ask again, so the opening balance is written with its currency and not as a bare number.
 * (Found by the browser journey, step 3b: the amount once showed as `116.500` instead of `₺116.500`.)
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen } from "@testing-library/react";

const { api, client } = vi.hoisted(() => ({
  api: { baslangicDurumu: vi.fn(), firmaOlustur: vi.fn() },
  client: { get: vi.fn() },
}));
vi.mock("@/lib/api/baslangic", () => api);
vi.mock("@/hooks/useWaitingCounts", () => ({ useWaitingCounts: () => ({ total: 0, loading: false, failed: false }) }));  // the badge's count is not what this test is about
vi.mock("@/lib/api/client", () => ({ apiClient: client }));
vi.mock("next-auth/react", () => ({ useSession: () => ({ status: "authenticated", data: null, update: vi.fn() }) }));
vi.mock("@/components/org/SizeProfileCard", () => ({ SizeProfileCard: () => null, default: () => null }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/lib/api/ledger", async () => (await import("./dashboard-mocks")).ledgerModule);

import BaslangicPage from "@/app/(dashboard)/baslangic/page";
import { ledgerSpies, renderWithQuery } from "./dashboard-mocks";

const org = (over: Record<string, unknown>) => ({
  data: { data: { org_id: "o1", name: "Deniz", locale: "tr-TR", base_currency: "TRY", base_currency_confirmed: false, ...over } },
});

describe("Başlangıç org currency", () => {
  beforeEach(() => {
    api.baslangicDurumu.mockReset();
    client.get.mockReset();
    ledgerSpies.getCashRadar.mockReset();
    ledgerSpies.getCashRadar.mockResolvedValue({ starting_cash_cents: 116_500_00, starting_cash_as_of: "2026-11-23" });
  });

  it("writes the opening balance with its currency although /org/me was first answered before any row existed", async () => {
    api.baslangicDurumu.mockResolvedValue({
      firma: { var: true, ad: "Deniz" },
      veri: { analiz_sayisi: 2, parasut_bagli: false },
      son_analiz: null,
      tamamlanan_analiz: 2,
      onay_bekleyen: [],
      otomatik: { eposta: false, parasut_otomatik: false },
      analizler: { calisan: 0, onay_bekleyen: 0, tamamlanan: 2, basarisiz: 0 },
    });
    const answers = [
      org({ effective_currency: null, base_state: "no_data" }),
      org({ effective_currency: "TRY", base_state: "single_unconfirmed" }),
    ];
    let orgCalls = 0;
    client.get.mockImplementation(async (url: string) => {
      if (url !== "/org/me") return { data: { data: {} } };
      return answers[Math.min(orgCalls++, answers.length - 1)];
    });
    renderWithQuery(<BaslangicPage />);
    expect(await screen.findByText(/23\.11\.2026 tarihinde ₺116\.500/)).toBeInTheDocument();
  });
});
