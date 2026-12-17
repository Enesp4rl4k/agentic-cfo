/**
 * Pazartesi bülteni: what the owner reads on Monday and how they answer it.
 *
 * The API is mocked with the shape backend/app/services/monday_briefing.py returns.
 * This checks the page's side of the contract: the three sentences are shown as the
 * server wrote them (the page computes nothing), a company with nothing known gets no
 * invented calm, and an answer goes to the server and is confirmed only once it is saved.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getMondayBriefing = vi.fn();
const respondToMondayBriefing = vi.fn();
vi.mock("@/lib/api/briefing", () => ({
  getMondayBriefing: (...args: unknown[]) => getMondayBriefing(...args),
  respondToMondayBriefing: (...args: unknown[]) => respondToMondayBriefing(...args),
  // The release card (BriefingRelease) has its own test; here the briefing has no e-mail.
  getBriefingDeliveries: () => Promise.resolve([]),
  releaseMondayBriefing: vi.fn(),
}));
vi.mock("@/lib/api/orgs", async () => (await import("./dashboard-mocks")).orgsModule);

// The Monday screen also shows the route and the count of waiting decisions.
const getCashRadar = vi.fn();
const getProposedSettlements = vi.fn();
const getPossibleDuplicates = vi.fn();
const listPlanChanges = vi.fn();
vi.mock("@/lib/api/ledger", () => ({
  getCashRadar: (...a: unknown[]) => getCashRadar(...a),
  getProposedSettlements: (...a: unknown[]) => getProposedSettlements(...a),
  getPossibleDuplicates: (...a: unknown[]) => getPossibleDuplicates(...a),
}));
// The promised-collections section (the same one as /bu-hafta) reads the chase marks.
vi.mock("@/lib/api/receivable-chase", () => ({
  getReceivableChases: () => Promise.resolve({ can_mark: true, marks: [], customer_delays: [] }),
  markReceivableChased: vi.fn(),
  undoReceivableChase: vi.fn(),
}));
vi.mock("@/lib/api/planChanges", () => ({
  listPlanChanges: (...a: unknown[]) => listPlanChanges(...a),
}));

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import { membershipSpies, membershipsFor } from "./dashboard-mocks";
import BultenPage from "@/app/(dashboard)/bulten/page";

const briefing = (over: Record<string, unknown> = {}) => ({
  briefing_id: "brief_org1_202505",
  org_id: "org1",
  week_start: "2025-02-01",
  week_end: "2025-02-07",
  starting_cash_cents: 100_000_00,
  net_change_cents: -20_000_00,
  end_balance_cents: 80_000_00,
  approaching_title: "Demir Çelik A.Ş.",
  approaching_amount_cents: 40_000_00,
  approaching_date: "2025-02-04",
  action_type: "collect",
  action_title: "Örnek Müşteri Ltd.'den tahsilatı öne çek",
  action_detail: "Vadesi 5 Şubat.",
  action_amount_cents: 20_000_00,
  sentence_radar: "Bu hafta net nakit pozisyonunuzda 20.000,00 TL azalış var; tahmini hafta sonu bakiyesi 80.000,00 TL.",
  sentence_obligation: "En yakın ödeme: Demir Çelik A.Ş., 40.000,00 TL, 4 Şubat.",
  sentence_action: "Önce şunu yapın: Örnek Müşteri Ltd.'den tahsilatı öne çekin.",
  full_text: "",
  verified: true,
  fallback_used: false,
  balance_known: true,
  has_data: true,
  balance_as_of: "2025-01-30",
  balance_age_days: 2,
  balance_stale: false,
  runway_status: "computed",
  runway_months: 4,
  runway_level: "warning",
  runway_basis: "known",
  runway_attention: false,
  runway_line: "Uyarı: Nakit pisti yaklaşık 4,0 ay (31 Mart 2026 ekstresindeki kasa ₺120.000,00).",
  fingerprint: "fp-seen",
  ...over,
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 30_000 }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <BultenPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  membershipSpies.getMemberships.mockResolvedValue(membershipsFor("owner"));
  getMondayBriefing.mockReset();
  respondToMondayBriefing.mockReset();
  getCashRadar.mockReset();
  getCashRadar.mockResolvedValue({ weeks: [], starting_cash_cents: null });
  getProposedSettlements.mockReset();
  getProposedSettlements.mockResolvedValue([]);
  getPossibleDuplicates.mockReset();
  getPossibleDuplicates.mockResolvedValue([]);
  listPlanChanges.mockReset();
  listPlanChanges.mockResolvedValue({ changes: [], canDecide: false });
});

describe("Pazartesi bülteni", () => {
  it("shows the three sentences exactly as the server wrote them", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    expect(await screen.findByText(/20\.000,00 TL azalış/)).toBeTruthy();
    expect(screen.getByText(/Demir Çelik A\.Ş\., 40\.000,00 TL/)).toBeTruthy();
    expect(screen.getByText(/tahsilatı öne çekin/)).toBeTruthy();
  });

  it("labels the balance with its statement's day and warns when it is old", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    const fresh = show();
    expect(await screen.findByText("30 Ocak ekstresine göre kasa")).toBeTruthy();
    expect(screen.queryByText(/gün önceki ekstreye dayanıyor/)).toBeNull();
    fresh.unmount();

    getMondayBriefing.mockResolvedValue(briefing({ balance_as_of: "2024-12-23", balance_age_days: 40, balance_stale: true }));
    show();
    expect(await screen.findByText("Son bilinen bakiye")).toBeTruthy();
    // An old balance is the last known one and has no week-end figure beside it (no verdict from it).
    expect(screen.queryByText("Hafta sonu kasa")).toBeNull();
    expect(screen.getByText("Bu bakiye 40 gün önceki ekstreye dayanıyor")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Yeni ekstre yükle" }).getAttribute("href")).toBe("/baglan");
  });

  it("names the week the briefing covers", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    // The week in words ("1–7 Şubat 2025"), never as two ISO dates.
    expect(await screen.findByText(/1–7 Şubat 2025/)).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/2025-02-0[17]/);
  });

  it("says so when the sentence text was replaced by the deterministic template", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ fallback_used: true }));
    show();
    expect(await screen.findByText(/şablon/i)).toBeTruthy();
  });

  it("offers no answer and invents no calm when nothing is known about the company", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ has_data: false }));
    show();
    expect(await screen.findByText(/henüz seyir defteri yok/i)).toBeTruthy();
    expect(screen.queryByText(/20\.000,00 TL azalış/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Yaptım" })).toBeNull();
    expect(screen.getByRole("link", { name: /Verilerimi bağla/ })).toBeTruthy();
  });

  it("sends the answer with the briefing it answers and confirms once saved", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    respondToMondayBriefing.mockResolvedValue({
      decision_id: "d1",
      status: "closed",
      chosen_option_label: "Yaptım",
      briefing_id: "brief_org1_202505",
    });
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Yaptım" }));
    await waitFor(() => expect(respondToMondayBriefing).toHaveBeenCalledTimes(1));
    expect(respondToMondayBriefing).toHaveBeenCalledWith("done", "2025-02-01", "fp-seen");
    // "Yaptım" is the owner's statement: saved as that, not as a proven payment.
    expect(await screen.findByText(/Yaptığınızı bildirdiniz/)).toBeTruthy();
    expect(screen.getByText(/banka ekstresi satırı gösterene kadar/)).toBeTruthy();
  });

  it("confirms a deferred answer plainly", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    respondToMondayBriefing.mockResolvedValue({
      decision_id: "d1", status: "open", chosen_option_label: "Ertele", briefing_id: "brief_org1_202505",
    });
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Ertele" }));
    expect(await screen.findByText(/Yanıtınız kaydedildi/)).toBeTruthy();
  });

  it("maps the three buttons to the three answers the server knows", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    respondToMondayBriefing.mockResolvedValue({
      decision_id: "d1",
      status: "open",
      chosen_option_label: "Ertele",
      briefing_id: "brief_org1_202505",
    });
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Ertele" }));
    await waitFor(() => expect(respondToMondayBriefing).toHaveBeenCalledWith("deferred", "2025-02-01", "fp-seen"));
  });

  it("does not claim the answer was saved when the server refused it", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    // The API client rejects with an Error carrying the server's `detail` and the status.
    respondToMondayBriefing.mockRejectedValue(
      Object.assign(new Error("Bu bülten için kayıt açılamıyor: şirketin tamamlanmış bir analizi yok."), {
        status: 409,
      }),
    );
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Gerek yok" }));
    expect(await screen.findByText(/tamamlanmış bir analizi yok/)).toBeTruthy();
    expect(screen.queryByText(/Yanıtınız kaydedildi/)).toBeNull();
  });

  it("reloads the briefing when it changed after the owner read it", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    respondToMondayBriefing.mockRejectedValue(
      Object.assign(new Error("Bülten siz gördükten sonra değişti (yeni veri geldi)."), { status: 409 }),
    );
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Yaptım" }));
    expect(await screen.findByText(/gördükten sonra değişti/)).toBeTruthy();
    expect(screen.queryByText(/Yanıtınız kaydedildi/)).toBeNull();
    await waitFor(() => expect(getMondayBriefing).toHaveBeenCalledTimes(2));
  });

  it("says it could not load rather than showing an empty week", async () => {
    getMondayBriefing.mockRejectedValue(new Error("boom"));
    show();
    expect(await screen.findByText(/yüklenemedi/)).toBeTruthy();
  });

  it("makes the radar sentence the headline and shows the briefing's own figures", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    const h1 = await screen.findByRole("heading", { level: 1 });
    expect(h1.textContent).toMatch(/20\.000,00 TL azalış/);
    expect(screen.getByText("30 Ocak ekstresine göre kasa")).toBeTruthy();
    expect(screen.getByText("Hafta sonu kasa")).toBeTruthy();
    expect(screen.getByText("En yakın ödeme")).toBeTruthy();
  });

  it("shows no balance figure when the balance is not known", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ balance_known: false, starting_cash_cents: null }));
    show();
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByText("30 Ocak ekstresine göre kasa")).toBeNull();
    expect(screen.queryByText("Hafta sonu kasa")).toBeNull();
    expect(screen.getByText("Bu hafta net değişim")).toBeTruthy();
  });

  it("counts the decisions waiting across the lists the approvals page shows", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    getProposedSettlements.mockResolvedValue([{ id: "s1" }]);
    getPossibleDuplicates.mockResolvedValue([{ id: "d1" }]);
    listPlanChanges.mockResolvedValue({ changes: [{ id: "c1" }], canDecide: true });
    show();
    expect(await screen.findByText(/3 kalem sizin kararınızı bekliyor/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Onay bekleyenleri incele" }).getAttribute("href")).toBe("/onay");
  });

  it("does not claim nothing waits when a list could not be read", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    getPossibleDuplicates.mockRejectedValue(new Error("down"));
    show();
    await screen.findByRole("heading", { level: 1 });
    await waitFor(() => expect(getPossibleDuplicates).toHaveBeenCalled());
    expect(screen.queryByText(/seni bekleyen bir karar yok/)).toBeNull();
  });

  it("ends with the weekly loop, every step a link from Monday", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    const loop = await screen.findByRole("contentinfo", { name: "Haftalık döngü" });
    expect(loop.querySelectorAll("a")).toHaveLength(4);
    expect(loop.querySelector("[aria-current='page']")).toBeNull();
  });

  it("says a measured runway with its months, beside the week's answer", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    show();
    expect(await screen.findByTestId("runway-text")).toHaveProperty("textContent", expect.stringContaining("yaklaşık 4,0 ay"));
    expect(screen.getByTestId("runway-value").textContent).toBe("4 ay");
    expect(screen.queryByTestId("runway-assumed")).toBeNull();
  });

  it("puts a critical runway above everything else", async () => {
    getMondayBriefing.mockResolvedValue(
      briefing({ runway_level: "critical", runway_months: 1.7, runway_line: "KRİTİK: Nakit pisti yaklaşık 1,7 ay." }),
    );
    show();
    const card = await screen.findByRole("alert");
    expect(card.textContent).toContain("KRİTİK: Nakit pisti yaklaşık 1,7 ay.");
    const heading = screen.getByRole("heading", { level: 1 });
    // The runway card precedes the week's first sentence in the page.
    expect(card.compareDocumentPosition(heading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("badges an assumed basis where the number is", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ runway_basis: "assumed" }));
    show();
    expect(await screen.findByTestId("runway-assumed")).toBeTruthy();
  });

  it("says unknown, with no figure, when the balance is not known", async () => {
    getMondayBriefing.mockResolvedValue(
      briefing({
        runway_status: "no_balance",
        runway_months: null,
        runway_level: null,
        runway_basis: null,
        runway_line: "Kasa bakiyesi bilinmiyor — nakit pisti hesaplanamadı.",
      }),
    );
    show();
    expect(await screen.findByText("Kasa bakiyesi bilinmiyor — nakit pisti hesaplanamadı.")).toBeTruthy();
    expect(screen.getByTestId("runway-value").textContent).toBe("Bilinmiyor");
  });
});

describe("Cevaplanmış bülten", () => {
  it("shows what is on record instead of the three buttons, and changes it only when asked", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ answer: { response: "done", label: "Yaptım", answered_at: "2025-02-01T09:00:00Z", decision_id: "d1" } }));
    respondToMondayBriefing.mockResolvedValue({ decision_id: "d1", status: "open", chosen_option_label: "Ertele", briefing_id: "brief_org1_202505" });
    show();
    expect(await screen.findByText("Yanıtınız kayıtlı: Yaptım.")).toBeTruthy();
    expect(screen.getByText(/Yaptığınızı bildirdiniz/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Yaptım" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Gerek yok" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Değiştir" }));
    fireEvent.click(await screen.findByRole("button", { name: "Ertele" }));
    await waitFor(() => expect(respondToMondayBriefing).toHaveBeenCalledWith("deferred", "2025-02-01", "fp-seen"));
  });

  it("the same action returning in a later week: older answer is history ('daha önce'), buttons are back", async () => {
    getMondayBriefing.mockResolvedValue(
      briefing({
        answer: null,
        previous_answer: { response: "deferred", same_action: true, week_start: "2025-01-04", answered_at: "2025-01-05T09:00:00Z", action_title: "x: Alfa", decision_id: "d3" },
      }),
    );
    show();
    expect(await screen.findByRole("button", { name: "Yaptım" })).toBeTruthy();
    expect(screen.getByTestId("briefing-previous-answer").textContent).toBe("Bu öneriye daha önce yanıtınız: Ertele — 5 Ocak 2025.");
  });

  it("shows an answer given to an earlier action as history, never as this action's answer", async () => {
    getMondayBriefing.mockResolvedValue(
      briefing({
        action_title: "Tahsilat takibi: Örnek Müşteri Alfa Ltd.",
        answer: null,
        previous_answer: {
          response: "done",
          label: "Yaptım (sahibi yaptığını bildirdi)",
          answered_at: "2025-02-01T09:00:00Z",
          action_title: "Tahsilatı öne çek: Örnek Müşteri Gama Market",
          decision_id: "d-gama",
        },
      }),
    );
    show();
    expect(await screen.findByRole("button", { name: "Yaptım" })).toBeTruthy();
    expect(screen.getByTestId("briefing-previous-answer").textContent).toBe(
      "Önceki öneriye yanıtınız: Yaptım — Örnek Müşteri Gama Market, 1 Şubat 2025.",
    );
    expect(screen.queryByText(/Yanıtınız kayıtlı/)).toBeNull();
    expect(screen.queryByTestId("briefing-recorded")).toBeNull();
  });

  it("shows no history line when nothing was answered before, nor when this action has its own answer", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ answer: null, previous_answer: null }));
    show();
    expect(await screen.findByRole("button", { name: "Yaptım" })).toBeTruthy();
    expect(screen.queryByTestId("briefing-previous-answer")).toBeNull();
  });

  it("shows the answer of the action that came back, without the history line", async () => {
    getMondayBriefing.mockResolvedValue(
      briefing({
        answer: { response: "done", label: "Yaptım", answered_at: "2025-02-01T09:00:00Z", decision_id: "d1" },
        previous_answer: { response: "deferred", label: "Ertele", answered_at: "2025-02-02T09:00:00Z", action_title: "x: Alfa", decision_id: "d2" },
      }),
    );
    show();
    expect(await screen.findByText("Yanıtınız kayıtlı: Yaptım.")).toBeTruthy();
    expect(screen.queryByTestId("briefing-previous-answer")).toBeNull();
  });

  it("asks while nothing is answered", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ answer: null }));
    show();
    expect(await screen.findByRole("button", { name: "Yaptım" })).toBeTruthy();
    expect(screen.queryByText(/Yanıtınız kayıtlı/)).toBeNull();
  });
});

describe("Pazartesi bülteni: what the headline depends on and what the radar counts", () => {
  it("shows the week's end balance beside the same balance without the late customer's invoice", async () => {
    getMondayBriefing.mockResolvedValue(briefing({
      balance_known: true,
      late_payer_inflow_cents: 190_000_00,
      late_payer_days: 22,
      late_payer_names: ["ÖRNEK MARKET"],
      end_balance_without_late_cents: -110_000_00,
    }));
    show();
    await screen.findByText("Hafta sonu kasa");
    const label = screen.getByText(/gelmezse hafta sonu kasa/);
    expect(label.textContent).toContain("190.000");
    expect(label.parentElement?.textContent).toContain("110.000");
  });

  it("adds no such figure for a week that rests on no late customer", async () => {
    getMondayBriefing.mockResolvedValue(briefing({ late_payer_inflow_cents: 0, late_payer_names: [], end_balance_without_late_cents: null }));
    show();
    await screen.findByText("Hafta sonu kasa");
    expect(screen.queryByText(/gelmezse hafta sonu kasa/)).toBeNull();
  });

  it("writes what the radar counts and leaves out from the radar's own data, not from a fixed sentence", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    getCashRadar.mockResolvedValue({
      weeks: [], starting_cash_cents: null, recurring_payables_cents: 165_000_00, tax_obligations_cents: 0,
      not_included: ["Çek ve senetler", "Vergi ve SGK yükümlülükleri"],
    });
    show();
    const line = await screen.findByTestId("radar-scope");
    await waitFor(() => expect(line.textContent).toContain("Radar şunları sayıyor: kira, maaş gibi düzenli ödemeler."));
    expect(line.textContent).toContain("Saymadıkları: Çek ve senetler; Vergi ve SGK yükümlülükleri.");
    expect(line.textContent).not.toContain("kira, vergi, çek vb.");
  });

  it("says the radar added no rent, payroll or tax line when it projected none", async () => {
    getMondayBriefing.mockResolvedValue(briefing());
    getCashRadar.mockResolvedValue({ weeks: [], starting_cash_cents: null, recurring_payables_cents: 0, tax_obligations_cents: 0, not_included: [] });
    show();
    const line = await screen.findByTestId("radar-scope");
    await waitFor(() => expect(line.textContent).toContain("kira, maaş ve vergi satırı eklemedi"));
    expect(line.textContent).toContain("saymadığını bildirdiği bir kalem yok");
  });

  it("says next to the week's balance that it counts invoices with an unanswered bank match, and adds no second balance", async () => {
    getMondayBriefing.mockResolvedValue(briefing({
      balance_known: true,
      unanswered_match_note: "Bu haftanın bakiyesi, bankada eşleşme önerisi bekleyen ₺80.000,00 borç tutarını da sayıyor; ödeme banka bakiyesinde zaten olabilir, bu yüzden iki kez sayılmış olabilir.",
    }));
    show();
    const note = await screen.findByTestId("unanswered-match-note");
    expect(note.textContent).toContain("₺80.000,00 borç");
    expect(screen.getAllByText("Hafta sonu kasa")).toHaveLength(1);
  });
});
