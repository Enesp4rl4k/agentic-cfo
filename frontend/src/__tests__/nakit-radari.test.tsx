/**
 * Nakit Radarı: what a person sees from the 13-week radar.
 *
 * The API is mocked with the shape backend/tests/test_cash_radar.py pins. This
 * checks the page's side of the contract: a balance is shown only when the
 * statement proved one, a gap names its week and what could be done, and what
 * the radar did not count is said beside it.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getCashRadar = vi.fn();
const getMondayBriefing = vi.fn().mockResolvedValue(null);
const respondToMondayBriefing = vi.fn().mockResolvedValue({ decision_id: "dec1", chosen_option_label: "Yaptım" });

vi.mock("@/lib/api/ledger", () => ({
  getAssumedSettlements: vi.fn().mockResolvedValue([]),
  undoSettlement: vi.fn(),
  getCashRadar: (...args: unknown[]) => getCashRadar(...args),
  getMondayBriefing: (...args: unknown[]) => getMondayBriefing(...args),
  respondToMondayBriefing: (...args: unknown[]) => respondToMondayBriefing(...args),
}));
// The answer card is the one /bu-hafta uses (BriefingAnswer): it reads and writes through the briefing client.
vi.mock("@/lib/api/briefing", () => ({
  getMondayBriefing: (...args: unknown[]) => getMondayBriefing(...args),
  respondToMondayBriefing: (...args: unknown[]) => respondToMondayBriefing(...args),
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

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) =>
    React.createElement("a", { href, ...rest }, children),
}));

import NakitRadariPage from "@/app/(dashboard)/nakit-radari/page";
import { openingCashFixture } from "./dashboard-mocks";
import { radar, runway, week } from "./radar-fixtures";

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <NakitRadariPage />
    </QueryClientProvider>,
  );
}

// Braces: a function returned from beforeEach is run as its teardown.
beforeEach(() => {
  getCashRadar.mockReset();
});

describe("Nakit Radarı", () => {
  it("shows the proven balance with the day of its statement", async () => {
    getCashRadar.mockResolvedValue(radar());
    show();
    expect(await screen.findByText("Başlangıç nakdi")).toBeTruthy();
    expect(screen.getByText("1 hesap, 1 Ocak ekstresi")).toBeTruthy();
    expect(screen.getByText("Bakiye")).toBeTruthy();
    expect(screen.queryByText("Banka bakiyesi bilinmiyor")).toBeNull();
  });

  it("says the balance is unknown, and shows movement instead of a balance", async () => {
    getCashRadar.mockResolvedValue(radar({ starting_cash_cents: null, starting_cash_as_of: null }));
    show();
    expect(await screen.findByText("Banka bakiyesi bilinmiyor")).toBeTruthy();
    expect(screen.getByText("Birikmiş hareket")).toBeTruthy();
    expect(screen.queryByText("Bakiye")).toBeNull();
    expect(screen.queryByText("Nakit açığı")).toBeNull();
  });

  it("names the week of a gap, its cause and the actions", async () => {
    getCashRadar.mockResolvedValue(radar({
      weeks: [week(1), week(2), week(3, { outflow_cents: 120_000_00, end_balance_cents: -70_000_00 })],
      shortfall: {
        week: 3, week_start: "2025-01-15", week_end: "2025-01-21", shortfall_cents: 70_000_00,
        driver: "3. haftada Ana Tedarikci AS 1.200,00 ödemesi bakiyeyi eksiye düşürüyor.",
        actions: [
          { type: "early_collection", title: "Tahsilatı öne çek: Sadik Musteri", detail: "Alacak bekleniyor.", amount_cents: 20_000_00 },
          { type: "financing", title: "En düşük bakiye: eksi ₺70.000,00", detail: "Açık 3. haftada başlıyor; bakiye 3. haftanın sonunda en düşük seviyesine iniyor.", amount_cents: 70_000_00 },
        ],
      },
    }));
    show();
    expect(await screen.findByText("Nakit açığı")).toBeTruthy();
    expect(screen.getByText(/Ana Tedarikci AS/)).toBeTruthy();
    expect(screen.getByText("Tahsilatı öne çek: Sadik Musteri")).toBeTruthy();
    expect(screen.getByText("En düşük bakiye: eksi ₺70.000,00")).toBeTruthy();
  });

  it("lists what the radar does not count", async () => {
    getCashRadar.mockResolvedValue(radar({
      undated_receivables_cents: 25_000_00,
      overdue_receivables: [{ id: "r1", counterparty: "Eski Musteri", amount_cents: 40_000_00, expected_date: "2024-12-15" }],
      beyond_horizon_cents: 9_000_00,
      other_currency_items: 2,
    }));
    show();
    expect(await screen.findByText("Radara dahil değil")).toBeTruthy();
    expect(screen.getByText("Vergi ve SGK yükümlülükleri")).toBeTruthy();
    expect(screen.getByText("Vadesi olmayan alacak")).toBeTruthy();
    expect(screen.getByText(/Eski Musteri/)).toBeTruthy();
    expect(screen.getByText("13 hafta sonrası")).toBeTruthy();
    expect(screen.getByText("Başka para birimli kalem")).toBeTruthy();
  });

  it("puts the two queues that wait for a person in one block, each with its own link", async () => {
    getCashRadar.mockResolvedValue(radar({
      not_included: [
        "Kira, maaş gibi düzenli ödemeler",
        "3 kayıt incelemenizi bekliyor",
        "Karar bekleyen 1 belge (₺1.000,00 ödeme): mükerrer olabilir, siz karar verene kadar radarda yok",
      ],
      awaiting_decision: {
        rows: { count: 3, text: "3 kayıt incelemenizi bekliyor", path: "/bekleyen-kayitlar" },
        documents: {
          count: 1,
          text: "Karar bekleyen 1 belge (₺1.000,00 ödeme): mükerrer olabilir, siz karar verene kadar radarda yok",
          path: "/onay",
        },
      },
    }));
    show();
    expect(await screen.findByText("Kararınızı bekleyenler")).toBeTruthy();
    expect(screen.getByText("İncelenmesi gereken kayıtlar:")).toBeTruthy();
    expect(screen.getByText("Mükerrer olabilecek belgeler:")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Karar ver" }).getAttribute("href")).toBe("/bekleyen-kayitlar");
    expect(screen.getByRole("link", { name: "Belgeleri gör ve karar ver" }).getAttribute("href")).toBe("/onay");
    // each sentence is said once: in the block, not again in the plain list
    expect(screen.getAllByText(/3 kayıt incelemenizi bekliyor/).length).toBe(1);
    expect(screen.getAllByText(/Karar bekleyen 1 belge/).length).toBe(1);
    expect(screen.getByText("Kira, maaş gibi düzenli ödemeler")).toBeTruthy();
  });

  it("shows no block when nothing waits", async () => {
    getCashRadar.mockResolvedValue(radar({ awaiting_decision: null }));
    show();
    await screen.findByText("Radara dahil değil");
    expect(screen.queryByText("Kararınızı bekleyenler")).toBeNull();
  });

  it("links the held-documents line to the screen where a person answers", async () => {
    getCashRadar.mockResolvedValue(radar({
      not_included: ["Karar bekleyen 2 belge"],
      held_documents: { count: 2, review_path: "/onay", by_reason: { many_versions: 2 } },
    }));
    show();
    const link = await screen.findByText("Belgeleri gör ve karar ver");
    expect(link.closest("a")?.getAttribute("href")).toBe("/onay");
  });

  it("points an empty company at its documents", async () => {
    getCashRadar.mockResolvedValue(radar({
      starting_cash_cents: null, starting_cash_as_of: null,
      weeks: [week(1), week(2), week(3)],
    }));
    show();
    const link = await screen.findByRole("link", { name: "Verilerimi bağla" });
    expect(link.getAttribute("href")).toBe("/baglan");
  });

  it("says so when the radar cannot be read", async () => {
    getCashRadar.mockRejectedValue(new Error("boom"));
    show();
    expect(await screen.findByText("Nakit radarı yüklenemedi.")).toBeTruthy();
    // ... and it can be asked again
    getCashRadar.mockResolvedValue(radar());
    fireEvent.click(screen.getAllByRole("button", { name: "Yeniden dene" })[0]);
    await waitFor(() => expect(screen.queryByText("Nakit radarı yüklenemedi.")).toBeNull());
  });

  it("renders the logbook (Seyir Defteri) when available", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue({
      briefing_id: "brief_123",
      org_id: "org1",
      full_text: "Bu hafta net nakit pozisyonunuzda 50.000 TL net giriş beklenmektedir.",
      action_title: "Tahsilat Takibi",
      action_detail: "Demir Çelik A.Ş. ödemesi",
      action_amount_cents: 50000_00,
      verified: true,
      has_data: true,
      balance_known: true,
      action_type: "collection_followup",
      fallback_used: false,
      week_start: "2025-02-03",
      fingerprint: "fp-radar",
    });
    show();
    expect(await screen.findByText("Seyir Defteri")).toBeTruthy();
    expect(screen.getByText("Banka bakiyesi ekstreyle doğrulandı")).toBeTruthy();
    expect(screen.getByText(/Bu hafta net nakit pozisyonunuzda/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Yaptım" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Ertele" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Gerek yok" })).toBeTruthy();
  });

  it("answers the briefing it shows, fingerprint and all", async () => {
    // A second, hand-written client here sent no fingerprint after the backend
    // began to require one, and every answer from this page was refused (422).
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue({
      briefing_id: "brief_123", org_id: "org1", full_text: "Metin.", action_title: "Tahsilat Takibi",
      action_detail: "", action_amount_cents: 0, verified: true, fallback_used: false,
      week_start: "2025-02-03", fingerprint: "fp-radar",
    });
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Yaptım" }));
    await waitFor(() =>
      expect(respondToMondayBriefing).toHaveBeenCalledWith("done", "2025-02-03", "fp-radar"),
    );
  });

  it("a briefing that cannot be loaded says so with a retry instead of vanishing", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockRejectedValueOnce(new Error("boom"));
    show();
    expect(await screen.findByText("Bu bölüm yüklenemedi")).toBeTruthy();
    getMondayBriefing.mockResolvedValue({
      briefing_id: "b", org_id: "org1", full_text: "Metin.", action_title: "", action_detail: "", action_amount_cents: 0,
      verified: true, fallback_used: false, week_start: "2025-02-03", fingerprint: "fp", action_type: "none",
    });
    fireEvent.click(screen.getByText("Yeniden dene"));
    expect(await screen.findByText("Metin.")).toBeTruthy();
  });

  it("a failed answer is said next to the buttons, the buttons stay usable and nothing reads as recorded", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue({
      briefing_id: "brief_123", org_id: "org1", full_text: "Metin.", action_title: "Tahsilat Takibi",
      action_detail: "", action_amount_cents: 0, verified: true, fallback_used: false, action_type: "collection_followup",
      week_start: "2025-02-03", fingerprint: "fp-radar",
    });
    respondToMondayBriefing.mockRejectedValueOnce(new Error("sunucu yanıt vermedi"));
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Yaptım" }));
    expect(await screen.findByText(/Yanıt kaydedilemedi/)).toBeTruthy();
    expect(screen.queryByText(/Yanıtınız kayıtlı/)).toBeNull();
    expect((screen.getByRole("button", { name: "Yaptım" }) as HTMLButtonElement).disabled).toBe(false);
    respondToMondayBriefing.mockResolvedValueOnce({ decision_id: "d", chosen_option_label: "Yaptım" });
    fireEvent.click(screen.getByRole("button", { name: "Yaptım" }));
    await waitFor(() => expect(screen.queryByText(/Yanıt kaydedilemedi/)).toBeNull());
  });

  const withAnswer = (over: Record<string, unknown>) => ({
    briefing_id: "brief_123", org_id: "org1", full_text: "Metin.", action_title: "Tahsilat Takibi: Gama Market",
    action_detail: "", action_amount_cents: 0, verified: true, fallback_used: false, action_type: "collection_followup",
    week_start: "2025-02-03", fingerprint: "fp-radar", ...over,
  });

  it("shows the stored answer instead of asking again: same card, same words as /bu-hafta, after a reload too", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(withAnswer({ answer: { response: "deferred", decision_id: "d1", answered_at: "2025-02-04T09:00:00Z" } }));
    show();
    expect(await screen.findByText("Yanıtınız kayıtlı: Ertele.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Değiştir" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Yaptım" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Değiştir" }));
    expect(await screen.findByRole("button", { name: "Gerek yok" })).toBeTruthy();
  });

  it("the same action asked again next week: last week's answer is history, the buttons are back", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(withAnswer({
      week_start: "2025-02-10",
      previous_answer: { response: "deferred", same_action: true, week_start: "2025-02-03", answered_at: "2025-02-04T09:00:00Z", action_title: "Tahsilat Takibi: Gama Market" },
    }));
    show();
    expect(await screen.findByTestId("briefing-previous-answer")).toBeTruthy();
    expect(screen.getByTestId("briefing-previous-answer").textContent).toBe("Geçen hafta yanıtınız: Ertele — 4 Şubat 2025.");
    expect(screen.getByRole("button", { name: "Ertele" })).toBeTruthy();
  });

  it("'Gerek yok' given to the same action earlier still stands and can be changed", async () => {
    getCashRadar.mockResolvedValue(radar());
    getMondayBriefing.mockResolvedValue(withAnswer({
      week_start: "2025-02-10",
      answer: { response: "dismissed", carried: true, week_start: "2025-02-03", answered_at: "2025-02-04T09:00:00Z" },
    }));
    show();
    expect(await screen.findByText("Yanıtınız kayıtlı: Gerek yok.")).toBeTruthy();
    expect(screen.getByTestId("briefing-carried").textContent).toContain("4 Şubat 2025");
    expect(screen.getByRole("button", { name: "Değiştir" })).toBeTruthy();
  });

  it("shows the measured runway in the summary, and a critical one before the answer", async () => {
    getCashRadar.mockResolvedValue(radar({ runway: runway() }));
    const first = show();
    expect(await screen.findByTestId("runway-value")).toBeTruthy();
    expect(screen.getByTestId("runway-text").textContent).toContain("yaklaşık 4,0 ay yeter");
    first.unmount();

    getCashRadar.mockResolvedValue(radar({ runway: runway({ level: "critical", runway_months: 1.7, message: "KRİTİK: yaklaşık 1,7 ay." }) }));
    show();
    const card = await screen.findByRole("alert");
    expect(card.textContent).toContain("KRİTİK: yaklaşık 1,7 ay.");
  });

  it("styles a low runway on an old statement as attention, with the upload link and no critical label", async () => {
    getCashRadar.mockResolvedValue(radar({
      runway: runway({
        level: "warning", basis: "assumed", runway_months: 1.5, attention: true, stale: true, upload_path: "/upload",
        message: "DİKKAT: Son ekstreye göre nakit pisti yaklaşık 1,5 ay. Bu bakiye 25 gün önceki ekstreden.",
      }),
    }));
    show();
    const card = await screen.findByTestId("runway-card");
    expect(card.getAttribute("data-attention")).toBe("true");
    expect(screen.getByTestId("runway-attention")).toBeTruthy();
    expect(screen.getByTestId("runway-upload").getAttribute("href")).toBe("/upload");
    expect(card.textContent).not.toContain("Kritik");
  });

  it("says a runway under a month as that, not as a zero that reads like unknown", async () => {
    getCashRadar.mockResolvedValue(radar({
      runway: runway({ level: "critical", runway_months: 0, message: "KRİTİK: Nakit pisti 1 aydan az (2 günden az)." }),
    }));
    show();
    expect((await screen.findByTestId("runway-value")).textContent).toBe("1 aydan az");
  });

  it("says cash that is already gone as that, known or assumed, never as 'under a month'", async () => {
    getCashRadar.mockResolvedValue(radar({
      runway: runway({ level: "critical", runway_months: 0, cash_gone: true, opening_cash_cents: -100_00, message: "KRİTİK: Kasa bakiyesi sıfır ya da altında: nakit bitmiş" }),
    }));
    const first = show();
    expect((await screen.findByTestId("runway-value")).textContent).toBe("Nakit bitmiş");
    first.unmount();
    getCashRadar.mockResolvedValue(radar({
      runway: runway({ level: "warning", basis: "assumed", attention: true, runway_months: 0, cash_gone: true, message: "DİKKAT: Son ekstreye göre nakit bitmiş görünüyor" }),
    }));
    show();
    expect((await screen.findByTestId("runway-value")).textContent).toBe("Son ekstreye göre nakit bitmiş görünüyor");
  });

  it("says unknown with no figure when there is no proven balance, and names the statement that failed", async () => {
    getCashRadar.mockResolvedValue(radar({
      starting_cash_cents: null,
      starting_cash_as_of: null,
      opening_cash: null,
      runway: runway({ status: "no_balance", runway_months: null, level: null, basis: null, message: "Kasa bakiyesi bilinmiyor — nakit pisti hesaplanamadı." }),
      unproven_statements: [{ job_id: "j1", filename: "ekstre.pdf", reason: "2 satır bekliyor" }],
    }));
    show();
    expect(await screen.findByTestId("runway-value")).toHaveProperty("textContent", "Bilinmiyor");
    expect(screen.getByText("ekstre.pdf: 2 satır bekliyor")).toBeTruthy();
  });

  it("badges an assumption, lists accounts with their dates and keeps other currencies apart", async () => {
    getCashRadar.mockResolvedValue(radar({
      runway: runway({ basis: "assumed" }),
      opening_cash: {
        ...openingCashFixture,
        basis: "assumed",
        basis_note: "yalnızca 2 bakiye adımıyla doğrulandı",
        accounts: [
          { name: "banka-a.pdf", job_id: "a", as_of: "2025-01-01", balance_cents: 80_000_00, currency: "TRY", behind_days: 0, lagging: false },
          { name: "banka-b.pdf", job_id: "b", as_of: "2024-11-20", balance_cents: 20_000_00, currency: "TRY", behind_days: 42, lagging: true },
        ],
      },
      other_currency_balances: [{ currency: "USD", balance_cents: 5_000_00, as_of: "2025-01-01", accounts: 1 }],
    }));
    show();
    expect(await screen.findByTestId("runway-assumed")).toBeTruthy();
    const details = screen.getByTestId("balance-details");
    expect(details.textContent).toContain("yalnızca 2 bakiye adımıyla doğrulandı");
    expect(details.textContent).toContain("banka-b.pdf");
    expect(details.textContent).toContain("42 gün eski");
    expect(details.textContent).toContain("Ayrı gösterilir");
  });
});
