/**
 * Ekran denemesi 23 Aralık (bulgu 2, 3, 5, 7, 14b): bekleyen satır toplamdan ayrı durur, sonuç kartının sayıları birbiriyle
 * tutar ve sorunun sorulduğu ekrana götürür, bakiye kontrolü önizlemede görünür, tahmin ekranda ve kâğıtta "tahmini"dir.
 */
import React from "react";
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

import { tr } from "@/lib/i18n/messages/tr";

const getJobStatus = vi.fn();
vi.mock("@/lib/api/cfo", () => ({ getJobStatus: (...a: unknown[]) => getJobStatus(...a) }));
vi.mock("@/hooks/useI18n", () => ({ useI18n: () => ({ locale: "tr", t: tr }) }));
vi.mock("@/hooks/useOrgSettings", () => ({ useOrgSettings: () => ({ org: { locale: "tr-TR", base_currency: "TRY" } }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import { OnizlemeKarti } from "@/components/veri/OnizlemeKarti";
import { UploadResult } from "@/components/veri/UploadResult";
import { Group } from "@/components/bu-hafta/MoneySections";
import type { Onizleme } from "@/lib/api/veri";
import type { ItemRow } from "@/lib/bu-hafta";
import temel from "./fixtures/onizleme/bozuk-bakiye-satiri.json";

const onizleme = (ek: Partial<Onizleme>): Onizleme => ({ ...(JSON.parse(JSON.stringify(temel)) as Onizleme), mutabakat: [], ...ek });
const ciz = (o: Onizleme) => render(<ul><OnizlemeKarti dosya="e.csv" onizleme={o} mesgul={false} hata={null} onOnayla={() => {}} onVazgec={() => {}} /></ul>);
const metin = (el: HTMLElement) => (el.textContent ?? "").replace(/\s/g, " ");

describe("dosya toplamları", () => {
  it("bekleyen satırı ayrı satırda, toplama katmadan söyler", () => {
    const { container } = ciz(onizleme({
      dosya_toplamlari: [{ para: "TRY", hareket: 3, giris_kurus: 1_509_250, cikis_kurus: 906_003, toplanamayan: 0,
        bekleyen: { hareket: 1, giris_kurus: 4_829_600, cikis_kurus: 0, toplanamayan: 0 } }],
    }));
    expect(metin(container)).toContain("Toplam giriş₺15.092,50");
    expect(metin(container)).toContain("Karar bekleyen: 1 satır, giriş ₺48.296,00; toplamlara dahil değil.");
  });

  it("hepsi bekliyorsa sıfır toplam göstermez", () => {
    const { container } = ciz(onizleme({
      dosya_toplamlari: [{ para: "TRY", hareket: 0, giris_kurus: 0, cikis_kurus: 0, toplanamayan: 0,
        bekleyen: { hareket: 2, giris_kurus: 100, cikis_kurus: 200, toplanamayan: 0 } }],
    }));
    expect(metin(container)).not.toContain("Toplam giriş");
    expect(metin(container)).toContain("Karar bekleyen: 2 satır, giriş ₺1,00, çıkış ₺2,00; toplamlara dahil değil.");
  });
});

describe("bakiye sütunu kontrolü", () => {
  const ortak = { para: "TRY", acilis: "0.00", hareket_toplami: "39235.97", beklenen_kapanis: "39235.97", kapanis: "54328.47",
    fark: "15092.50", satir: 7, bekleyen_dahil: { adet: 0, satirlar: [] } };

  it("tutmuyorsa farkı ve ilk tutmayan satırı söyler", () => {
    const { container } = ciz(onizleme({ bakiye_sutunu: { durum: "tutmuyor", ...ortak } }));
    expect(metin(container)).toContain(
      "TRY: açılış ₺0,00 + hareketler ₺39.235,97 = ₺39.235,97; ekstredeki kapanış ₺54.328,47. Tutmuyor (fark ₺15.092,50). İlk tutmayan satır: 7.",
    );
  });

  it("yönü bakiyeden çıkarılmış adımları saymaz ve kaç tane olduğunu söyler", () => {
    const kismi = { ...ortak, acilis: null, hareket_toplami: null, beklenen_kapanis: null, satir: null, adim: { sayilan: 4, sayilmayan: 2 } };
    const { container } = ciz(onizleme({ bakiye_sutunu: { durum: "tutuyor", ...kismi, fark: "0.00" } }));
    expect(metin(container)).toContain(
      "TRY: ekstredeki kapanış ₺54.328,47; kontrol edilebilen 4 bakiye adımı tutuyor. 2 adım sayılmadı: giriş/çıkış yönü bakiyeden çıkarıldı.",
    );
    const { container: c2 } = ciz(onizleme({ bakiye_sutunu: { durum: "tutmuyor", ...kismi, satir: 7 } }));
    expect(metin(c2)).toContain(
      "kontrol edilebilen 4 bakiye adımında tutmayan var (fark ₺15.092,50). 2 adım sayılmadı: giriş/çıkış yönü bakiyeden çıkarıldı. İlk tutmayan satır: 7.",
    );
  });

  it("satır sırası belli değilse kapanış rakamı yazmaz", () => {
    const { container } = ciz(onizleme({ bakiye_sutunu: { durum: "kontrol_edilemedi", neden: "sira_belirsiz" } }));
    expect(metin(container)).toContain("Bakiye kontrol edilemedi: satırların sırası belli değil.");
  });

  it("sütun yoksa kontrol edilemedi der", () => {
    const { container } = ciz(onizleme({ bakiye_sutunu: { durum: "kontrol_edilemedi", neden: "bakiye_sutunu_yok" } }));
    expect(metin(container)).toContain("Bakiye kontrol edilemedi: bakiye sütunu yok.");
  });
});

describe("sonuç kartı", () => {
  it("hesap sorusunda bekleyenleri aynı sayar ve Onay bekleyenler'e götürür", async () => {
    getJobStatus.mockResolvedValue({
      status: "completed", ledger_pending: false,
      ingest: { rows_read: 5, processed: 5, held: 0, summary_lines_skipped: 0,
        totals: { state: "added", active: 0, held_duplicates: 5, excluded: 0, already: 0 } },
    });
    render(<UploadResult jobId="j1" />);
    const card = await screen.findByTestId("upload-result");
    await waitFor(() => expect(card.textContent).toContain("0 satır toplamlara girdi, 5 kararınızı bekliyor"));
    expect([...card.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual(["/onay"]);
  });
});

const satir = (id: string, basis: "known" | "estimated", cents: number, neden = "tax_historical_median"): ItemRow => ({
  id, who: id, description: null, amountCents: cents, date: "2026-12-28", overdue: false, daysLate: null, dueDate: "2026-12-28",
  item: { id, counterparty: id, amount_cents: cents, basis, basis_reason: neden, basis_inputs: {} } as unknown as ItemRow["item"],
});
const grup = (rows: ItemRow[]) => (
  <div className="print-sheet">
    <Group title="Bu hafta vadesi gelenler" rows={rows} totalCents={rows.reduce((s, r) => s + r.amountCents, 0)} fmt={(v) => `₺${v}`} locale="tr-TR" showDue />
  </div>
);

describe("tahmin", () => {
  it("toplamın tümü tahminse başlık tahmini der", () => {
    render(grup([satir("GİB", "estimated", 1_900), satir("SGK", "estimated", 1_500)]));
    expect(screen.getByTestId("group-total").textContent).toBe("tahmini · ₺34");
  });

  it("karışıksa tahmini kısmı ayrıca söyler", () => {
    render(grup([satir("GİB", "estimated", 1_900), satir("Kira", "known", 1_500)]));
    expect(screen.getByTestId("group-total").textContent).toBe("₺34 (₺19 tahmini)");
  });

  it("kesin toplamda hiçbir şey eklemez", () => {
    render(grup([satir("Kira", "known", 1_500)]));
    expect(screen.getByTestId("group-total").textContent).toBe("₺15");
  });

  it("yalnız günü tahmin edilen alacağın kesin tutarına tahmini demez", () => {
    render(grup([satir("Yavaş AŞ", "estimated", 1_900, "customer_average_delay"), satir("Kira", "estimated", 1_500, "recurring_median")]));
    expect(screen.getByTestId("group-total").textContent).toBe("₺34 (₺15 tahmini)");
  });

  it("kâğıtta vadenin yanında düz metin olarak kalır", () => {
    const style = document.createElement("style");
    style.textContent = `.hidden { display: none; }\n${readFileSync(path.resolve(__dirname, "../styles/print.css"), "utf8")}`;
    document.head.appendChild(style);
    const { container } = render(grup([satir("GİB", "estimated", 1_900)]));
    const kagit = container.querySelector("[data-paper-only]") as HTMLElement;
    expect(kagit.textContent).toContain("tahmini");
    expect(kagit.parentElement?.textContent).toContain("Vade");
    expect(getComputedStyle(kagit).display).toBe("inline");
    style.remove();
  });
});
