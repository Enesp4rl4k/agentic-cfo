import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WeeklyDecisionOutcomes } from "@/components/decisions/WeeklyDecisionOutcomes";
import type { CurrencyOutcome, DecisionOutcomeRow } from "@/lib/decision-outcome";
import { tr } from "@/lib/i18n/messages/tr";

const get = vi.fn();
vi.mock("@/lib/api/client", () => ({ apiClient: { get: (...a: unknown[]) => get(...a) } }));
vi.mock("@/hooks/useI18n", () => ({ useI18n: () => ({ locale: "tr", t: tr }) }));
vi.mock("@/hooks/useOrgSettings", () => ({ useOrgSettings: () => ({ org: { locale: "tr-TR", base_currency: "TRY" } }) }));

const cur = (c: Partial<CurrencyOutcome>): CurrencyOutcome => ({
  currency: "TRY", expected_cents: 60000_00, matched_cents: 60000_00, matched_on: "2026-12-12", status: "confirmed",
  due_on: "2026-12-01", overdue_days: 0, before_response: false, ...c,
});
const row = (id: string, outcome: Partial<DecisionOutcomeRow["outcome"]>, extra: Partial<DecisionOutcomeRow> = {}): DecisionOutcomeRow => ({
  decision_id: id, topic: `Pazartesi Bülteni: Karar ${id}`, created_at: "2026-12-08T08:00:00+00:00", action_type: "collection_followup",
  briefing_id: id, expected_amount_cents: 60000_00, shown_text: null, week_start: null,
  owner_statement: { label: "Sahibin beyanı", response: "done", response_label: "Yaptım", responded_at: "2026-12-09T09:00:00+00:00", note: null, verified: false },
  outcome: { status: "confirmed", kind: "collection", unknown_reason: null, currencies: [cur({})], missing_item_count: 0, deferral: null, ...outcome },
  ...extra,
});
const reply = (rows: DecisionOutcomeRow[], total = rows.length) => ({ data: { data: rows, meta: { total } } });

function view() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><WeeklyDecisionOutcomes /></QueryClientProvider>);
}
const text = () => document.body.textContent ?? "";

beforeEach(() => get.mockReset());

describe("weekly decisions and their results", () => {
  it("confirmed: the owner's statement on its own line, then expected and actual", async () => {
    get.mockResolvedValue(reply([row("a", {})]));
    view();
    expect(await screen.findByText("Karar a")).toBeTruthy();
    expect(screen.getByText("Sahibin beyanı")).toBeTruthy();
    expect(text()).toContain("Yaptım · 9 Aralık 2026");
    expect(text()).toMatch(/Beklenen ₺60\.000 · Gerçekleşen ₺60\.000 — 12 Aralık 2026 tarihli banka kaydıyla eşleşti/);
  });

  it("partial", async () => {
    get.mockResolvedValue(reply([row("a", { status: "partial", currencies: [cur({ status: "partial", matched_cents: 20000_00 })] })]));
    view();
    await screen.findByText("Karar a");
    expect(text()).toMatch(/Gerçekleşen ₺20\.000 \/ ₺60\.000/);
  });

  it("not yet and overdue, with the before-response note", async () => {
    get.mockResolvedValue(reply([row("a", { status: "not_yet", currencies: [cur({ status: "not_yet", matched_cents: 0, matched_on: null, overdue_days: 9, before_response: true })] })]));
    view();
    await screen.findByText("Karar a");
    expect(text()).toContain("Henüz eşleşen ödeme yok · vadesi 9 gün geçti");
    expect(text()).toContain("Ödeme, yanıtınızdan önce gelmişti");
  });

  it("unknown, for an old row and for vanished invoices", async () => {
    get.mockResolvedValue(reply([
      row("a", { status: "unknown", unknown_reason: "no_item_ids", currencies: [] }),
      row("b", { currencies: [cur({})], missing_item_count: 2 }),
    ]));
    view();
    await screen.findByText("Karar a");
    expect(text()).toContain("Bilinmiyor: bu karar kaydında fatura bilgisi yok");
    expect(text()).toContain("2 tanesi artık yok");
  });

  it("deferral in plain words", async () => {
    get.mockResolvedValue(reply([row("a", { kind: "deferral", deferral: { state: "paid_before_new_date", original_due_date: null, new_date: "2026-12-17", paid_on: "2026-12-15" } })]));
    view();
    await screen.findByText("Karar a");
    expect(text()).toContain("Yeni tarihten önce ödendi (15 Aralık 2026; yeni tarih 17 Aralık 2026)");
  });

  it("two currencies stay two lines, never summed", async () => {
    get.mockResolvedValue(reply([row("a", { currencies: [cur({}), cur({ currency: "USD", expected_cents: 1000_00, matched_cents: 1000_00 })] })]));
    view();
    await screen.findByText("Karar a");
    const lines = screen.getAllByText(/^Beklenen [₺$]/);
    expect(lines).toHaveLength(2);
    expect(text()).toMatch(/\$1\.000/);
    expect(text()).not.toMatch(/61\.000/);
  });

  it("carries no verdict colour or icon", async () => {
    get.mockResolvedValue(reply([row("a", {})]));
    const { container } = view();
    await screen.findByText("Karar a");
    expect(container.querySelector("svg")).toBeNull();
    expect(container.innerHTML).not.toMatch(/green|emerald|red-|success/);
  });

  it("shows the week and the sentence the owner was shown when the record kept them", async () => {
    get.mockResolvedValue(reply([row("a", {}, { week_start: "2026-12-07", shown_text: "Bu hafta nakit 20.000 azalıyor. Önce tahsilatı öne çekin." })]));
    view();
    await screen.findByText("Karar a");
    expect(screen.getByText("7 Aralık 2026 haftası")).toBeTruthy();
    expect(screen.getByTestId("weekly-outcome-shown").textContent).toContain("Önce tahsilatı öne çekin.");
  });

  it("an older record without them keeps the topic and the record date, and invents nothing", async () => {
    get.mockResolvedValue(reply([row("a", {})]));
    view();
    await screen.findByText("Karar a");
    expect(screen.queryByTestId("weekly-outcome-shown")).toBeNull();
    expect(text()).not.toContain("haftası");
    expect(text()).toContain("Kayıt tarihi: 8 Aralık 2026");
  });

  it("empty", async () => {
    get.mockResolvedValue(reply([]));
    view();
    expect(await screen.findByText("Henüz yanıtlanmış haftalık karar yok")).toBeTruthy();
  });

  it("error: a plain message and a retry that asks again", async () => {
    get.mockRejectedValueOnce(Object.assign(new Error("boom"), { status: 500 }));
    get.mockResolvedValueOnce(reply([row("a", {})]));
    view();
    expect(await screen.findByRole("alert")).toBeTruthy();
    fireEvent.click(screen.getByText("Yeniden dene"));
    expect(await screen.findByText("Karar a")).toBeTruthy();
  });

  it("403 shows nothing at all", async () => {
    get.mockRejectedValueOnce(Object.assign(new Error("no"), { status: 403 }));
    const { container } = view();
    await waitFor(() => expect(get).toHaveBeenCalledTimes(1));
    await new Promise((r) => setTimeout(r, 50));
    expect(container.textContent).toBe("");
    expect(container.querySelector("section")).toBeNull();
  });

  it("'Daha fazla göster' asks for the next offset", async () => {
    get.mockResolvedValueOnce(reply([row("a", {})], 2));
    get.mockResolvedValueOnce(reply([row("b", {})], 2));
    view();
    await screen.findByText("Karar a");
    fireEvent.click(screen.getByText("Daha fazla göster"));
    expect(await screen.findByText("Karar b")).toBeTruthy();
    expect(get.mock.calls[1][1]).toEqual({ params: { limit: 20, offset: 1 } });
    expect(screen.queryByText("Daha fazla göster")).toBeNull();
  });
});
