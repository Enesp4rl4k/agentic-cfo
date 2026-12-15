/**
 * "Geçen haftadan bu yana ne değişti" on /bu-hafta: both values and the difference per row, the world-versus-new-data
 * wording, the sentence for a missing picture, rows that hide only when both sides are empty, restricted rows for a
 * read-only member, and no verdict anywhere.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { useSession } from "next-auth/react";
import { renderWithQuery } from "./dashboard-mocks";
import type { ChangeBlock, ChangeRecord, WeeklyChange, WeeklyChangeRows } from "@/lib/api/weekly-change";
import { signOf, visibleRows } from "@/lib/weekly-change";

const getWeeklyChange = vi.fn();
vi.mock("@/lib/api/weekly-change", () => ({ getWeeklyChange: (...a: unknown[]) => getWeeklyChange(...a) }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import { WeeklyChangeSection } from "@/components/bu-hafta/WeeklyChangeSection";

const none = { world: 0, new_data: 0, undetermined: 0 };
const block = (records: ChangeRecord[] = [], over: Partial<ChangeBlock> = {}): ChangeBlock => ({
  count: records.length, is_empty: records.length === 0, totals: [], origins: none, records, more: 0, ...over,
});
const lira = (cents: number, count = 1) => [{ currency: "TRY", count, amount_cents: cents }];

const rows = (over: Partial<WeeklyChangeRows> = {}): WeeklyChangeRows => ({
  balances: { rows: [] },
  collected: block(), payables_paid: block(), overdue_receivables: block(), overdue_payables: block(), entered_window: block(),
  promises: { restricted: false, kept: block(), passed: block(), new: block() },
  new_data: { is_empty: true, files: { count: 0, records: [], more: 0 }, rows_added: 0, rows_without_file: 0, waiting: { now: 0, new_since: 0, resolved_since: 0, path: "/bekleyen-kayitlar" } },
  decisions: { restricted: false, count: 0, by_kind: [], records: [], more: 0, path: "/kararlar" },
  ...over,
});
const change = (over: Partial<WeeklyChangeRows> = {}): WeeklyChange => ({
  week_start: "2026-12-14", as_of: "2026-12-14",
  previous: { available: true, anchor_date: "2026-12-07", recorded_at: "2026-12-07T05:00:00+00:00", days_apart: 7, snapshot_id: "s1" },
  rows: rows(over),
});
const balanceRow = {
  currency: "TRY", then: { balance_cents: 100_000_00, as_of: "2026-12-06" }, now: { balance_cents: 120_000_00, as_of: "2026-12-13" },
  diff_cents: 20_000_00, origin: "new_data" as const, age_days: 1, stale: false,
  statements: [{ id: "j1", label: "yeni-ekstre.csv", as_of: "2026-12-13", balance_cents: 120_000_00 }], path: "/upload",
};
const collectedRecord = (over: Partial<ChangeRecord> = {}): ChangeRecord => ({
  id: "r1", label: "Acme AŞ", amount_cents: 10_000_00, currency: "TRY", origin: "world", due_date: "2026-12-10", paid_on: "2026-12-11", ...over,
});

beforeEach(() => getWeeklyChange.mockReset());

describe("WeeklyChangeSection", () => {
  it("says there is no saved picture and shows nothing else", async () => {
    getWeeklyChange.mockResolvedValue({ week_start: "2026-12-14", as_of: "2026-12-14", previous: { available: false, sentence: "x" }, rows: null });
    renderWithQuery(<WeeklyChangeSection />);
    expect(await screen.findByText("Geçen hafta için kayıtlı bir özet yok.")).toBeInTheDocument();
    expect(screen.queryByTestId("change-collected")).toBeNull();
  });

  it("writes both sides of a balance with their statement dates, the plain difference and where it comes from", async () => {
    getWeeklyChange.mockResolvedValue(change({ balances: { rows: [balanceRow, { ...balanceRow, currency: "USD", then: null, diff_cents: null, origin: null, now: { balance_cents: 5_000_00, as_of: "2026-12-12" }, statements: [] }] } }));
    renderWithQuery(<WeeklyChangeSection />);
    const lira = await screen.findByTestId("change-balance-TRY");
    expect(within(lira).getByText(/Geçen hafta: ₺100\.000,00 \(6 Aralık 2026 tarihli ekstre\)/)).toBeInTheDocument();
    expect(within(lira).getByText(/Şimdi: ₺120\.000,00 \(13 Aralık 2026 tarihli ekstre\)/)).toBeInTheDocument();
    expect(within(lira).getByText("Fark: +₺20.000,00")).toBeInTheDocument();
    expect(within(lira).getByText("Bu fark yeni yüklenen ekstreden geliyor.")).toBeInTheDocument();
    const usd = screen.getByTestId("change-balance-USD");
    expect(within(usd).getByText("Geçen özette yok")).toBeInTheDocument();
    expect(within(usd).queryByText(/Fark:/)).toBeNull(); // nothing to compare with: no difference is made up
  });

  it("calls a stale statement stale and a difference it cannot place undetermined", async () => {
    getWeeklyChange.mockResolvedValue(change({ balances: { rows: [{ ...balanceRow, origin: "undetermined", stale: true, age_days: 9 }] } }));
    renderWithQuery(<WeeklyChangeSection />);
    expect(await screen.findByText("Bu haftanın ekstresi 9 günlük; karşılaştırma güncel değil.")).toBeInTheDocument();
    expect(screen.getByText("Farkın nereden geldiği ayırt edilemiyor.")).toBeInTheDocument();
  });

  it("opens the records behind a row on a click, each with its own dates and which news it is", async () => {
    getWeeklyChange.mockResolvedValue(change({
      collected: block([collectedRecord(), collectedRecord({ id: "r2", label: "Beta Ltd", origin: "new_data", promised_on: "2026-12-09" })],
        { totals: lira(20_000_00, 2), origins: { world: 1, new_data: 1, undetermined: 0 }, with_promise: 1 }),
    }));
    renderWithQuery(<WeeklyChangeSection />);
    const card = await screen.findByTestId("change-collected");
    expect(within(card).getByText("Geçen hafta açık olan 2 alacak şimdi kapandı: ₺20.000,00")).toBeInTheDocument();
    expect(within(card).getByText("1 tanesinde söz verilmişti")).toBeInTheDocument();
    expect(within(card).getByText("1 tanesi hafta içinde oldu; 1 tanesi yeni yüklenen veriden geliyor")).toBeInTheDocument();
    expect(screen.queryByTestId("record-r1")).toBeNull();
    fireEvent.click(within(card).getByRole("button", { name: "Kayıtları göster (2)" }));
    const first = screen.getByTestId("record-r1");
    expect(first).toHaveTextContent("Acme AŞ");
    expect(first).toHaveTextContent("Vade: 10 Aralık 2026");
    expect(first).toHaveTextContent("Ödeme tarihi: 11 Aralık 2026");
    expect(first).toHaveTextContent("Hafta içinde oldu");
    expect(first).toHaveTextContent("₺10.000,00");
    expect(screen.getByTestId("record-r2")).toHaveTextContent("Yeni yüklenen veriden geliyor");
  });

  it("keeps a row that has one empty side and writes its zero, and hides only a row empty on both", async () => {
    getWeeklyChange.mockResolvedValue(change({ overdue_receivables: block([{ id: "o1", label: "Gecikmiş AŞ", amount_cents: 5_00, currency: "TRY", origin: "world", days_overdue: 5 }], { totals: lira(5_00) }) }));
    renderWithQuery(<WeeklyChangeSection />);
    const card = await screen.findByTestId("change-overdue");
    expect(within(card).getByText("Alacaklar: 1 kalem, ₺5,00")).toBeInTheDocument();
    expect(within(card).getByText("Ödemeler: 0 kalem, —")).toBeInTheDocument();
    expect(screen.queryByTestId("change-collected")).toBeNull();
    expect(screen.queryByTestId("change-promises")).toBeNull();
    expect(screen.queryByTestId("change-new-data")).toBeNull();
  });

  it("totals currencies one by one, never together", async () => {
    getWeeklyChange.mockResolvedValue(change({
      collected: block([collectedRecord(), collectedRecord({ id: "u", currency: "USD", amount_cents: 300_00 })],
        { totals: [{ currency: "TRY", count: 1, amount_cents: 10_000_00 }, { currency: "USD", count: 1, amount_cents: 300_00 }] }),
    }));
    renderWithQuery(<WeeklyChangeSection />);
    expect(await screen.findByText(/₺10\.000,00, .*300,00/)).toBeInTheDocument();
  });

  it("lists the new data and what waits, and links to the waiting records", async () => {
    getWeeklyChange.mockResolvedValue(change({
      new_data: { is_empty: false, files: { count: 2, records: [{ id: "j1", label: "yeni-ekstre.csv", status: "completed", rows_added: 12, path: "/upload" }], more: 0 }, rows_added: 12, rows_without_file: 0, waiting: { now: 3, new_since: 1, resolved_since: 0, path: "/bekleyen-kayitlar" } },
    }));
    renderWithQuery(<WeeklyChangeSection />);
    const card = await screen.findByTestId("change-new-data");
    expect(within(card).getByText("2 dosya yüklendi")).toBeInTheDocument();
    expect(within(card).getByText("12 satır eklendi")).toBeInTheDocument();
    expect(within(card).getByText(/3 kayıt incelemenizi bekliyor \(1 tanesi bu hafta geldi\)/)).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "Bekleyen kayıtlar" })).toHaveAttribute("href", "/bekleyen-kayitlar");
  });

  it("lists the decisions of the week with a link to the history", async () => {
    getWeeklyChange.mockResolvedValue(change({
      decisions: { restricted: false, count: 2, by_kind: [{ kind: "owner_statement", label: "Sahibin beyanı", count: 2 }], records: [{ id: "d1", kind: "owner_statement", label: "Sahibin beyanı", outcome: "chased", decided_at: "2026-12-12T09:00:00+00:00", path: "/kararlar" }], more: 0, path: "/kararlar" },
    }));
    renderWithQuery(<WeeklyChangeSection />);
    const card = await screen.findByTestId("change-decisions");
    expect(within(card).getByText("Bu hafta kişilerin aldığı 2 karar kaydı var.")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "Karar geçmişini aç" })).toHaveAttribute("href", "/kararlar");
  });

  it("asks for nothing and draws nothing for a read-only member", async () => {
    const admin = vi.mocked(useSession)();
    vi.mocked(useSession).mockReturnValue({ data: { user: { role: "viewer" } }, status: "authenticated" } as unknown as ReturnType<typeof useSession>);
    const { container } = renderWithQuery(<WeeklyChangeSection />);
    vi.mocked(useSession).mockReturnValue(admin);
    expect(container).toBeEmptyDOMElement();
    expect(getWeeklyChange).not.toHaveBeenCalled();
  });

  it("draws no promises or decisions for a caller who may not read them", async () => {
    getWeeklyChange.mockResolvedValue(change({
      promises: { restricted: true }, decisions: { restricted: true },
      collected: block([collectedRecord()], { totals: lira(10_000_00) }),
    }));
    renderWithQuery(<WeeklyChangeSection />);
    await screen.findByTestId("change-collected");
    expect(screen.queryByTestId("change-promises")).toBeNull();
    expect(screen.queryByTestId("change-decisions")).toBeNull();
  });

  it("says so when no row has anything to list", async () => {
    getWeeklyChange.mockResolvedValue(change());
    renderWithQuery(<WeeklyChangeSection />);
    expect(await screen.findByText("Karşılaştırılan iki tablo arasında listelenecek bir fark yok.")).toBeInTheDocument();
  });

  it("is neutral: no verdict words and no colour for better or worse", async () => {
    getWeeklyChange.mockResolvedValue(change({ balances: { rows: [{ ...balanceRow, diff_cents: -5_00 }] }, collected: block([collectedRecord()], { totals: lira(10_000_00) }) }));
    const { container } = renderWithQuery(<WeeklyChangeSection />);
    await screen.findByTestId("change-balance-TRY");
    expect(screen.getByText("Fark: −₺5,00")).toBeInTheDocument();
    expect(container.innerHTML).not.toMatch(/text-(green|red|emerald|rose|destructive)|bg-(green|red)/);
    expect(container.textContent?.toLowerCase()).not.toMatch(/yüzünden|iyi hafta|kötü hafta|sayesinde/);
  });

  it("offers a retry when it cannot load", async () => {
    getWeeklyChange.mockRejectedValueOnce(new Error("x")).mockResolvedValue(change());
    renderWithQuery(<WeeklyChangeSection />);
    expect(await screen.findByText("Geçen haftayla karşılaştırma yüklenemedi")).toBeTruthy(); // its own text, not the generic one the radar sections use
    fireEvent.click(await screen.findByRole("button", { name: /Yeniden dene|Tekrar dene/ }));
    await waitFor(() => expect(getWeeklyChange).toHaveBeenCalledTimes(2));
  });
});

describe("weekly change helpers", () => {
  it("writes the sign of a difference without judging it", () => {
    expect([signOf(5), signOf(0), signOf(-5)]).toEqual(["+", "", "−"]);
  });

  it("hides a row only when both of its sides are empty", () => {
    const quiet = visibleRows(rows());
    expect(Object.values(quiet).some(Boolean)).toBe(false);
    expect(visibleRows(rows({ overdue_payables: block([collectedRecord()]) })).overdue).toBe(true);
    expect(visibleRows(rows({ promises: { restricted: true } })).promises).toBeNull();
  });
});
