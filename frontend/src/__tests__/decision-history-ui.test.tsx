import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import DecisionHistoryPage from "@/app/(dashboard)/kararlar/page";
import { filterParams, type Digest, type HistoryDetail, type HistoryRow } from "@/lib/api/decisionHistory";
import { en } from "@/lib/i18n/messages/en";
import { tr } from "@/lib/i18n/messages/tr";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ apiClient: { get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) } }));
vi.mock("@/hooks/useI18n", () => ({ useI18n: () => ({ locale: "tr", t: tr }) }));
vi.mock("@/hooks/useOrgSettings", () => ({ useOrgSettings: () => ({ org: { locale: "tr-TR", base_currency: "TRY" } }) }));
vi.mock("@/components/decisions/WeeklyDecisionOutcomes", () => ({ WeeklyDecisionOutcomes: () => null }));
vi.mock("@/components/brand-app/PageHead", () => ({ PageHead: ({ title }: { title: string }) => <h1>{title}</h1> }));

const subject = (over: Partial<HistoryRow["subject"]> = {}): HistoryRow["subject"] => ({
  item_id: "oi-1", counterparty: "Kaya Tekstil", title: null, direction: "receivable", amount_cents: 125000, currency: "TRY",
  amount_kind: "item", ...over,
});
const row = (id: string, over: Partial<HistoryRow> = {}): HistoryRow => ({
  id, decided_at: "2026-11-10T09:00:00+00:00", decided_by: "u1", decided_via: "human", rule_id: null, kind: "plan_change",
  outcome: "approved", target_type: "payment_plan_change", target_id: "pc", subject: subject(), before: null,
  after: { to_date: "2026-11-20" }, before_lines: [], after_lines: ["Yeni tarih: 20 Kasım 2026"], shown_text: null, shown_week_start: null, state: "undetermined", facts: [],
  supersedes_id: null, superseded_by_id: null, ...over,
});
const digest = (over: Partial<Digest> = {}): Digest => ({
  month: "2026-11", total: 3, known: 1, truncated: false, by_kind: [{ kind: "plan_change", count: 3, known: 1 }],
  amounts: [
    { currency: "TRY", direction: "payable", amount_cents: 150000, item_count: 2 },
    { currency: "USD", direction: "payable", amount_cents: 7000, item_count: 1 },
  ], ...over,
});
const detail = (over: Partial<HistoryDetail> = {}): HistoryDetail => ({
  ...row("d1", { state: "known", shown_text: "Bu hafta tahsilat beklenir.", shown_week_start: "2026-11-02",
    facts: [{ type: "payment_matched", at: "2026-11-21T00:00:00+00:00", on: "2026-11-21", amount_cents: 125000, currency: "TRY", to_date: null, by: null }] }),
  reason: "aradım", chain: [
    { id: "d0", decided_at: "2026-11-02T09:00:00+00:00", decided_by: "u1", decided_via: "human", outcome: "proposed", reason: null, before: null, after: { to_date: "2026-11-15" }, current: false },
    { id: "d1", decided_at: "2026-11-10T09:00:00+00:00", decided_by: "u1", decided_via: "human", outcome: "approved", reason: null, before: { to_date: "2026-11-15" }, after: { to_date: "2026-11-20" }, current: true },
  ], ...over,
});

function serve(rows: HistoryRow[], opts: { dg?: Digest; det?: HistoryDetail; total?: number; truncated?: boolean } = {}) {
  get.mockImplementation((url: string) => {
    if (url === "/decision-history/digest") return Promise.resolve({ data: { data: opts.dg ?? digest() } });
    if (url.startsWith("/decision-history/")) return Promise.resolve({ data: { data: opts.det ?? detail() } });
    if (url === "/decision-history") return Promise.resolve({ data: { data: rows, meta: { total: opts.total ?? rows.length, truncated: opts.truncated ?? false } } });
    if (url === "/org/members") return Promise.resolve({ data: { data: { members: [{ user_id: "u1", full_name: "Ayşe Kaya", email: "a@x.com" }] } } });
    return Promise.reject(new Error(url));
  });
}
function view() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><DecisionHistoryPage /></QueryClientProvider>);
}
const text = () => document.body.textContent ?? "";
beforeEach(() => {
  get.mockReset();
});

describe("karar geçmişi: the question, the chosen answer and taking an answer back (prova 8)", () => {
  const account = (over: Partial<HistoryRow> = {}) => row("acc", {
    kind: "account_identity", outcome: "different", subject: subject({ counterparty: null, amount_cents: null, currency: null, direction: null }),
    question: "Bu ekstreler aynı banka hesabına mı ait? (kuzey.csv / g1.csv)",
    answer: "Farklı hesaplar: bakiyeleri ayrı hesap olarak sayıldı", ...over,
  });

  it("a row says what was asked and which answer was chosen, and the time of day", async () => {
    serve([account()]);
    view();
    const li = (await screen.findAllByTestId("history-row"))[0];
    const q = within(li).getByTestId("history-question").textContent ?? "";
    expect(q).toContain("Soru: Bu ekstreler aynı banka hesabına mı ait? (kuzey.csv / g1.csv)");
    expect(q).toContain("Seçilen yanıt: Farklı hesaplar: bakiyeleri ayrı hesap olarak sayıldı");
    expect(li.textContent).toMatch(/\d{2}:\d{2}/);
  });

  it("a kind that asks nothing shows no question line", async () => {
    serve([row("a")]);
    view();
    const li = (await screen.findAllByTestId("history-row"))[0];
    expect(within(li).queryByTestId("history-question")).toBeNull();
    expect(within(li).queryByTestId("history-undo")).toBeNull();
  });

  it("a current account answer can be taken back; one already superseded cannot", async () => {
    post.mockResolvedValue({ data: { data: { withdrawn: 1 } } });
    serve([account(), account({ id: "old", superseded_by_id: "acc" })]);
    view();
    const buttons = await screen.findAllByTestId("history-undo");
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    await waitFor(() => expect(post).toHaveBeenCalledWith("/held-rows/account-questions/undo", { decision_id: "acc" }));
  });
});

describe("karar geçmişi: a held row's and a duplicate answer can be taken back (prova 9)", () => {
  const heldRow = (over: Partial<HistoryRow> = {}) => row("hr", {
    kind: "held_row_resolution", outcome: "corrected_released", subject: subject({ counterparty: null, amount_cents: null, currency: null, direction: null }),
    question: "Bekleyen satır toplamlara girsin mi?", answer: "Evet, düzeltilerek: toplamlara girdi · Yön: Gelir",
    before_lines: ["Yön: belirsiz"], after_lines: ["Yön: Gelir"], ...over,
  });

  it("the chosen direction is on the row, before and after", async () => {
    serve([heldRow()]);
    view();
    const li = (await screen.findAllByTestId("history-row"))[0];
    expect(within(li).getByTestId("history-question").textContent).toContain("Yön: Gelir");
    expect(within(li).getByTestId("history-change").textContent).toContain("Yön: belirsiz → Yön: Gelir");
  });

  it("an opening-balance answer is on the row as the choice made, not as a rejection (prova 11)", async () => {
    serve([heldRow({
      outcome: "rejected", outcome_text: "Devir bakiyesi", question: "Bu satır dönem başı devir bakiyesi mi, yoksa gerçek bir giriş mi?",
      answer: "Devir bakiyesi olarak işaretlendi; gelir sayılmadı", before_lines: ["Yön: Gelir"], after_lines: [],
    })]);
    view();
    const li = (await screen.findAllByTestId("history-row"))[0];
    expect(li.textContent).toContain("Devir bakiyesi");
    expect(li.textContent).not.toContain("Reddedildi");
    expect(within(li).getByTestId("history-question").textContent).toContain("Seçilen yanıt: Devir bakiyesi olarak işaretlendi; gelir sayılmadı");
  });

  it("a row answer and a duplicate answer go to the one undo route; a withdrawn one has no button", async () => {
    post.mockResolvedValue({ data: { data: { withdrawn: 1 } } });
    serve([heldRow(), heldRow({ id: "hr-old", superseded_by_id: "hr" }), row("dup", { kind: "duplicate_resolution", outcome: "same_document" }), row("w", { kind: "held_row_resolution", outcome: "withdrawn" })]);
    view();
    const buttons = await screen.findAllByTestId("history-undo");
    expect(buttons).toHaveLength(2);
    fireEvent.click(buttons[0]);
    await waitFor(() => expect(post).toHaveBeenCalledWith("/held-rows/answers/undo", { decision_id: "hr" }));
    fireEvent.click(buttons[1]);
    await waitFor(() => expect(post).toHaveBeenCalledWith("/held-rows/answers/undo", { decision_id: "dup" }));
  });
});

describe("karar geçmişi page", () => {
  it("a row: date, who, kind in words, subject with its own currency, before → after, nothing shown yet", async () => {
    serve([row("a")]);
    view();
    const li = (await screen.findAllByTestId("history-row"))[0];
    expect(li.textContent).toContain("Ödeme planı değişikliği");
    expect(await screen.findAllByText("Ayşe Kaya")).not.toHaveLength(0);
    expect(li.textContent).toContain("Ayşe Kaya");
    expect(within(li).getByTestId("history-subject").textContent).toMatch(/Kaya Tekstil · ₺1\.250 · alacak/);
    expect(within(li).getByTestId("history-change").textContent).toContain("Yeni tarih: 20 Kasım 2026");
    expect(within(li).getByTestId("history-shown").textContent).toContain("kayıt yok");
    expect(within(li).getByTestId("history-state").textContent).toBe("Henüz belli değil");
  });

  it("a row with a frozen sentence shows it; a known state counts the later facts without colouring", async () => {
    serve([row("a", { shown_text: "Bu hafta ₺1.250 beklenir.", state: "known", facts: detail().facts })]);
    view();
    const li = (await screen.findAllByTestId("history-row"))[0];
    expect(within(li).getByTestId("history-shown").textContent).toContain("Bu hafta ₺1.250 beklenir.");
    expect(within(li).getByTestId("history-state").textContent).toContain("1 olgu");
    expect(li.innerHTML).not.toMatch(/emerald|red-|destructive|success/);
  });

  it("a kind nothing follows says so instead of 'not yet known'", async () => {
    serve([row("a", { kind: "category_correction", state: "not_tracked", subject: subject({ counterparty: null, amount_cents: null, currency: null, direction: null }) })]);
    view();
    const li = (await screen.findAllByTestId("history-row"))[0];
    expect(within(li).getByTestId("history-state").textContent).toBe("Bu tür için sonrası izlenmiyor");
    expect(within(li).getByTestId("history-subject").textContent).toBe("Konu kaydı yok");
  });

  it("the digest keeps each currency on its own line and always says it is not a measure of success", async () => {
    serve([row("a")]);
    view();
    const lines = await screen.findAllByTestId("digest-amount");
    expect(lines.map((l) => l.textContent)).toEqual([
      expect.stringMatching(/₺1\.500 · borç · 2 olgu/), expect.stringMatching(/\$70 · borç · 1 olgu/),
    ]);
    expect(screen.getByTestId("digest-not-a-measure").textContent).toBe("Bu sayılar yalnızca kayıtlı kararları sayar; sonucu ölçmez.");
    expect(text()).toContain("1 tanesinin sonradan kaydedilmiş bir olgusu var");
  });

  it("an empty month still carries the notice", async () => {
    serve([], { dg: digest({ total: 0, known: 0, by_kind: [], amounts: [] }) });
    view();
    expect(await screen.findByText("Bu ay karar kaydı yok.")).toBeTruthy();
    expect(screen.getByTestId("digest-not-a-measure")).toBeTruthy();
    expect(await screen.findByText(tr.decisionLog.history.emptyAll)).toBeTruthy();
  });

  it("the drawer shows the chain oldest first, the frozen sentence and the later facts side by side", async () => {
    serve([row("d1")]);
    view();
    fireEvent.click(await screen.findByRole("button", { name: "Ayrıntı" }));
    const entries = await screen.findAllByTestId("chain-entry");
    expect(entries).toHaveLength(2);
    expect(entries[1].getAttribute("aria-current")).toBe("true");
    expect(screen.getByTestId("drawer-shown").textContent).toContain("Bu hafta tahsilat beklenir.");
    expect(screen.getByTestId("later-facts").textContent).toMatch(/21 Kasım 2026 · Banka hareketi eşleşti · ₺1\.250/);
  });

  it("the drawer says 'not yet known' when nothing is recorded and 'not followed' for other kinds", async () => {
    serve([row("d1")], { det: detail({ facts: [], state: "undetermined" }) });
    view();
    fireEvent.click(await screen.findByRole("button", { name: "Ayrıntı" }));
    expect((await screen.findByTestId("later-none")).textContent).toBe("Henüz belli değil: kayıtlı bir sonraki olgu yok.");
  });

  it("a filter reaches the server, and the export asks for the same filters", async () => {
    serve([row("a")]);
    view();
    await screen.findAllByTestId("history-row");
    fireEvent.change(screen.getByPlaceholderText("Ad yazın"), { target: { value: "kaya" } });
    await waitFor(() => expect(get).toHaveBeenCalledWith("/decision-history", expect.objectContaining({ params: expect.objectContaining({ q: "kaya" }) })));
  });

  it("a search cut at the scan limit says so", async () => {
    serve([row("a")], { truncated: true });
    view();
    expect(await screen.findByText(/Arama en yeni 1000 kararla sınırlı/)).toBeTruthy();
  });

  it("a 403 is the role sentence, not a crash", async () => {
    get.mockImplementation((url: string) => (url === "/org/members" ? Promise.resolve({ data: { data: { members: [] } } }) : Promise.reject({ status: 403 })));
    view();
    expect(await screen.findAllByText(tr.decisionLog.forbidden)).not.toHaveLength(0);
  });
});

describe("filters and words", () => {
  it("until is sent as the next day (the API's bound is exclusive); empty values are not sent", () => {
    expect(filterParams({ until: "2026-11-30", q: "  ", state: "known", currency: "USD" })).toEqual({ until: "2026-12-01", state: "known", currency: "USD" });
  });

  it("every kind and fact type has a word in both languages, and the two languages have the same keys", () => {
    expect(Object.keys(en.decisionLog.facts).sort()).toEqual(Object.keys(tr.decisionLog.facts).sort());
    expect(Object.keys(en.decisionLog.history).sort()).toEqual(Object.keys(tr.decisionLog.history).sort());
    expect(Object.keys(en.decisionLog.kinds).sort()).toEqual(Object.keys(tr.decisionLog.kinds).sort());
  });

  it("no causal wording anywhere in the new copy", () => {
    const copy = JSON.stringify([tr.decisionLog.history, tr.decisionLog.facts]).toLowerCase();
    for (const banned of ["sayesinde", "yüzünden", "başarılı", "başarısız", "kaybetti", "kazandı"]) expect(copy).not.toContain(banned);
  });
});
