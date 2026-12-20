/**
 * The bank-statement preview card, fed with real answers of the local backend (`POST /veri/onizle`; trimmed copies in
 * `fixtures/onizleme/`, made from the files of backend/tests: a CSV with one bad row, a pair of rows that may be one
 * transaction, a date cell that disagrees with its column, a column that cannot be decided, an MT940 with one bad line).
 * Checks what the person is told: the sentences, the line numbers, and that nothing is blocked or pre-decided.
 */
import React from "react";
import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";

vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: "tr-TR", base_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, hasTrPack: true, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) =>
    React.createElement("a", { href, ...rest }, children),
}));

import { OnizlemeKarti } from "@/components/veri/OnizlemeKarti";
import type { Onizleme } from "@/lib/api/veri";
import bozukBakiye from "./fixtures/onizleme/bozuk-bakiye-satiri.json";
import bekleyenToplamda from "./fixtures/onizleme/bekleyen-satir-toplamda.json";
import olasiMukerrer from "./fixtures/onizleme/olasi-mukerrer.json";
import azinlikTarih from "./fixtures/onizleme/azinlik-tarih.json";
import celiskiliTarih from "./fixtures/onizleme/celiskili-tarih.json";
import mt940 from "./fixtures/onizleme/mt940-bozuk-61.json";
import dosyaToplamlari from "./fixtures/onizleme/dosya-toplamlari.json";

const FIXTURES = { bozukBakiye, bekleyenToplamda, olasiMukerrer, azinlikTarih, celiskiliTarih, mt940 };
const kopya = (f: unknown): Onizleme => JSON.parse(JSON.stringify(f)) as Onizleme;

function ciz(onizleme: Onizleme) {
  const onOnayla = vi.fn();
  const sonuc = render(<ul><OnizlemeKarti dosya="ekstre.csv" onizleme={onizleme} mesgul={false} hata={null} onOnayla={onOnayla} onVazgec={() => {}} /></ul>);
  return { ...sonuc, onOnayla };
}

describe("the fixtures are the backend's own answers", () => {
  it("carry exactly the fields the type declares (a field the backend adds must be typed here too)", () => {
    const ust = ["atlanan", "bakiye_zinciri", "bekleyen", "bicim", "eslesme", "imza", "mutabakat", "olasi_mukerrer", "onaylanabilir",
      "ornek", "para", "sayilar", "sutun_kararlari", "tarih_araligi", "uyarilar"];
    const sayilar = ["bekleyen", "hesaplanamayan", "kabul", "okunan", "olasi_mukerrer", "tekrar", "yeni"];
    for (const f of Object.values(FIXTURES)) {
      expect(Object.keys(f).sort()).toEqual(ust);
      expect(Object.keys(f.sayilar).sort()).toEqual(sayilar);
      expect(Object.keys(f.olasi_mukerrer).sort()).toEqual(["adet", "satirlar"]);
      for (const r of f.ornek) expect(Object.keys(r).sort()).toEqual(["aciklama", "olasi_mukerrer", "para", "tarih", "tutar_kurus", "yon"]);
      for (const k of f.sutun_kararlari) expect(Object.keys(k).sort()).toEqual(["azinlik", "durum", "esik", "kanit", "karar", "satirlar", "sonuc", "sutun"]);
    }
    for (const s of olasiMukerrer.olasi_mukerrer.satirlar) {
      expect(Object.keys(s).sort()).toEqual(["aciklama", "kaynak", "para", "satir", "tarih", "tutar_kurus", "yon"]);
    }
  });
});

describe("balance check", () => {
  it("says which line could not be read, instead of a difference", () => {
    ciz(kopya(bozukBakiye));
    expect(screen.getByText(/Bakiye kontrolü hesaplanamadı: 1 satır okunamadı \(satır 10\)\./)).toBeInTheDocument();
    expect(screen.getByText(/kısmi bir fark göstermiyoruz/)).toBeInTheDocument();
  });

  it("names a held row that was still added up, and says why that does not change the check", () => {
    ciz(kopya(bekleyenToplamda));
    expect(screen.getByText(/Tutuyor\./)).toBeInTheDocument();
    expect(screen.getByText(/Bekleyen 1 satır da toplamaya katıldı \(satır 9\):.*kendi rakamlarını/)).toBeInTheDocument();
  });

  it("says how many movements of an MT940 statement could not be read, and where", () => {
    ciz(kopya(mt940));
    expect(screen.getByText(/Bakiye kontrolü hesaplanamadı: 1 hareket okunamadı \(satır 7\)\./)).toBeInTheDocument();
  });

  it("says when a line's place in the file is not known, and when the list is only the first lines", () => {
    const o = kopya(bozukBakiye);
    o.mutabakat[0] = { ...o.mutabakat[0], belirsiz_satir: 4, satirlar: [10, 12], kalan_satir: 1 };
    ciz(o);
    expect(screen.getByText(/4 satır okunamadı \(satır 10, 12 ve diğerleri\)\..*1 satırın dosyadaki yeri bilinmiyor\./)).toBeInTheDocument();
  });

  it("keeps the older sentence for a check that could not be done for another reason", () => {
    const o = kopya(bozukBakiye);
    o.mutabakat[0] = { durum: "hesaplanamadi", neden: "bakiye_tutari_okunamadi" };
    ciz(o);
    expect(screen.getByText("Bakiye kontrolü yapılamadı: bakiye tutarı okunamadı")).toBeInTheDocument();
  });
});

describe("a balance line without a currency", () => {
  it("does not begin with a colon: the sentence starts at its first word", () => {
    const o = kopya(bozukBakiye);
    o.mutabakat[0] = { durum: "tutuyor", acilis: "100.00", hareket_toplami: "50.00", kapanis: "150.00" };
    const { container } = ciz(o);
    const metin = container.textContent ?? "";
    expect(metin).toContain("Açılış 100,00");
    expect(metin).not.toMatch(/(^|\s):\s*açılış/i);
    expect(metin).not.toContain(": açılış");
  });

  it("keeps the currency lead when the file names one", () => {
    const o = kopya(bozukBakiye);
    o.mutabakat[0] = { durum: "tutuyor", para: "USD", acilis: "100.00", hareket_toplami: "50.00", kapanis: "150.00" };
    const { container } = ciz(o);
    expect(container.textContent).toContain("USD: açılış");
  });
});

describe("possible duplicates", () => {
  it("counts them, lists them with both rows' details, flags the sample rows, and blocks nothing", () => {
    const { container, onOnayla } = ciz(kopya(olasiMukerrer));
    expect(screen.getByRole("heading", { name: "Aynı işlem olabilir — siz karar verin" })).toBeInTheDocument();
    const sayim = screen.getByText("Aynı işlem olabilir (sizin kararınız)").closest("div") as HTMLElement;
    expect(within(sayim).getByText("2")).toBeInTheDocument();
    const liste = container.querySelector("details") as HTMLElement;
    expect(within(liste).getByText("2 satırı göster")).toBeInTheDocument();
    const satirlar = within(liste).getAllByRole("listitem");
    expect(satirlar).toHaveLength(2);
    expect(satirlar[0].textContent).toContain("Satır 3");
    expect(satirlar[0].textContent).toContain("3 Şubat 2026");
    expect(satirlar[0].textContent).toContain("₺5.000,00");
    expect(satirlar[0].textContent).toContain("çıkış");
    expect(satirlar[0].textContent).toContain("KİRA ÖDEMESİ");
    expect(satirlar[0].textContent).toContain("eşi bu dosyada");
    expect(satirlar[1].textContent).toContain("KİRA ŞUBAT EFT 123");
    expect(screen.getAllByText("Aynı işlem olabilir", { selector: "span" })).toHaveLength(2);   // the badge on the two sample rows
    expect(screen.getByText(/2 satır aynı işlem olabilir; siz karar verin\. Hiçbiri atlanmadı\./)).toBeInTheDocument();
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0);                                    // nothing is pre-unticked
    const onayla = screen.getByRole("button", { name: "Onayla ve yükle" });
    expect(onayla).toBeEnabled();
    fireEvent.click(onayla);
    expect(onOnayla).toHaveBeenCalledTimes(1);
  });

  it("says when the twin is already in the company's records, and when only the first rows are listed", () => {
    const o = kopya(olasiMukerrer);
    o.olasi_mukerrer = { adet: 40, satirlar: o.olasi_mukerrer.satirlar.map((s) => ({ ...s, kaynak: "kayit" as const })) };
    ciz(o);
    expect(screen.getAllByText("eşi kayıtlarınızda zaten var")).toHaveLength(2);
    expect(screen.getByText("İlk 2 satır gösteriliyor; toplam 40 satır.")).toBeInTheDocument();
  });

  it("shows no section when nothing is flagged", () => {
    ciz(kopya(azinlikTarih));
    expect(screen.queryByText("Aynı işlem olabilir — siz karar verin")).not.toBeInTheDocument();
  });
});

describe("column decisions", () => {
  it("tells a majority decision in one sentence: the column, what was decided, how many cells, which line was held", () => {
    ciz(kopya(azinlikTarih));
    const cumle = "«Tarih» sütununda sırayı belli eden 8 hücrenin 7 tanesi gün/ay sırasında; 1 hücre uymuyor, o satır bekletildi (satır 6).";
    expect(screen.getAllByText(cumle)).toHaveLength(1);                                       // the warning does not say it a second time
    expect(screen.queryByText(/çoğunluğun okumasına uymadı/)).not.toBeInTheDocument();
  });

  it("says the column could not be decided, why, and what the person can do", () => {
    ciz(kopya(celiskiliTarih));
    const metin = screen.getByText(/«Tarih» sütununda tarihlerin gün\/ay mı ay\/gün mü olduğuna karar verilemedi/).textContent ?? "";
    expect(metin).toContain("3 tanesi gün/ay, 3 tanesi ay/gün");
    expect(metin).toContain("en az %80 ile en az 4 hücre eşiğini geçmedi");
    expect(metin).toContain("yeniden yükleyebilir");
    expect(metin).toContain("Bekleyen kayıtlar sayfasında kendiniz karar verebilirsiniz");
    expect(screen.getByText(/7 satırda tarih belirsiz \(gün\/ay sırası\) \(satır 3, 4, 5, 6, 7, 8, 9\)/)).toBeInTheDocument();
  });

  it("names the lines the server gives for the held cells, not the ones other rows wait on", () => {
    const o = kopya(azinlikTarih);
    o.bekleyen.sorunlar = [{ kod: "date_unreadable", adet: 3, satirlar: [6, 8, 9] }];       // other rows wait under the same reason
    ciz(o);
    expect(screen.getByText("«Tarih» sütununda sırayı belli eden 8 hücrenin 7 tanesi gün/ay sırasında; 1 hücre uymuyor, o satır bekletildi (satır 6).")).toBeInTheDocument();
  });

  it("says the count without lines when the server does not send them (older server)", () => {
    const o = kopya(azinlikTarih);
    delete (o.sutun_kararlari[0] as { satirlar?: number[] }).satirlar;
    ciz(o);
    expect(screen.getByText("«Tarih» sütununda sırayı belli eden 8 hücrenin 7 tanesi gün/ay sırasında; 1 hücre uymuyor, o satır bekletildi.")).toBeInTheDocument();
  });

  it("tells a decimal-sign decision and several held lines", () => {
    const o = kopya(azinlikTarih);
    o.sutun_kararlari = [{ karar: "ondalik_ayraci", sutun: "Borç, Alacak", durum: "cogunlukla", sonuc: ",", kanit: { ",": 9, ".": 2 }, azinlik: 2, esik: { oran: 0.8, en_az: 4 }, satirlar: [4, 11] }];
    o.uyarilar = [{ kod: "sutun_karari_cogunlukla", params: { sutun: "Borç, Alacak", karar: "ondalik_ayraci", azinlik: 2 } }];
    ciz(o);
    expect(screen.getByText("«Borç, Alacak» sütunlarında ondalık ayracını belli eden 11 hücrenin 9 tanesi virgül kullanıyor; 2 hücre uymuyor, o satırlar bekletildi (satır 4, 11).")).toBeInTheDocument();
  });
});

describe("letters line", () => {
  it("says the letters were read, and keeps the technical name only in the tooltip", () => {
    const { container } = ciz(kopya(azinlikTarih));
    const satir = screen.getByText("Harfler sorunsuz okundu");
    expect(satir).toHaveAttribute("title", "Karakter kodlaması: cp1254");
    expect(container.textContent).not.toContain("cp1254");
  });

  it("says some letters could not be read and what to do", () => {
    const o = kopya(azinlikTarih);
    o.bicim.kodlama_sorunlu = true;
    ciz(o);
    expect(screen.getByText("Bazı harfler okunamadı; dosya UTF-8 olarak kaydedildiğinde okunabilir")).toHaveAttribute("title", "Karakter kodlaması: cp1254");
  });

  it("claims nothing when the server does not say (older server)", () => {
    const o = kopya(azinlikTarih);
    delete (o.bicim as { kodlama_sorunlu?: boolean }).kodlama_sorunlu;
    ciz(o);
    expect(screen.queryByText(/Harfler sorunsuz okundu|harfler okunamadı/)).not.toBeInTheDocument();
  });
});

describe("warnings this version does not know", () => {
  it("are said in a generic line that names the code, never dropped and never a crash", () => {
    const o = kopya(azinlikTarih);
    o.uyarilar.push({ kod: "gelecekteki_uyari", params: { x: 1 } }, { kod: "sutun_karari_baska", params: {} });
    ciz(o);
    expect(screen.getAllByText(/Dosya için bir not var \((gelecekteki_uyari|sutun_karari_baska)\) ama bu sürüm ne dediğini gösteremiyor/)).toHaveLength(2);
  });

  it("use the server's own text when it sends one", () => {
    const o = kopya(azinlikTarih);
    o.uyarilar.push({ kod: "gelecekteki_uyari", mesaj: "Sunucunun kendi cümlesi." });
    ciz(o);
    expect(screen.getByText("Sunucunun kendi cümlesi.")).toBeInTheDocument();
  });

  it("a column decision of a kind this version does not know is said as unknown", () => {
    const o = kopya(azinlikTarih);
    o.sutun_kararlari = [{ ...o.sutun_kararlari[0], karar: "baska_karar" as never }];
    o.uyarilar = [{ kod: "sutun_karari_cogunlukla", params: { sutun: "Tarih", karar: "baska_karar", azinlik: 1 } }];
    ciz(o);
    expect(screen.getByText(/«Tarih» sütunu için bir okuma kararı kaydedildi ama türünü \(baska_karar\) tanımıyoruz/)).toBeInTheDocument();
  });

  it("a warning with no params still renders", () => {
    const o = kopya(azinlikTarih);
    o.uyarilar = [{ kod: "olasi_mukerrer" }];
    expect(() => ciz(o)).not.toThrow();
  });
});

describe("guard: no ISO date and no raw decimal in any of the cards", () => {
  it.each(Object.entries(FIXTURES))("%s", (_ad, f) => {
    const { container } = ciz(kopya(f));
    expect(container.textContent).not.toMatch(/\d{4}-\d{2}-\d{2}/);
    expect(container.textContent).not.toMatch(/\d+\.\d{2}(?!\d)(?<![\d.,]\d{3}\.\d{2})/);
  });
});

describe("the totals of the file's rows", () => {
  it("shows total in, total out and number of movements without any opening or closing label in the file", () => {
    const o = kopya(dosyaToplamlari);
    expect(o.mutabakat).toEqual([]);
    ciz(o);
    const blok = screen.getByLabelText("TRY");
    expect(within(blok).getByText("Toplam giriş").nextSibling).toHaveTextContent("50,50");
    expect(within(blok).getByText("Toplam çıkış").nextSibling).toHaveTextContent("350,00");
    expect(within(blok).getByText("Hareket sayısı").nextSibling).toHaveTextContent("4");
    expect(screen.getByText(/bakiye değildir ve para birimleri birbirine eklenmez/)).toBeInTheDocument();
    expect(screen.queryByText(/kapanış/i)).not.toBeInTheDocument();
  });

  it("keeps currencies apart, shows the rows with no stated currency as their own block, and names the rows left out", () => {
    const o = kopya(dosyaToplamlari);
    o.dosya_toplamlari = [
      { para: "TRY", hareket: 3, giris_kurus: 1000, cikis_kurus: 250, toplanamayan: 1 },
      { para: "USD", hareket: 2, giris_kurus: 500, cikis_kurus: 0, toplanamayan: 0 },
      { para: null, hareket: 2, giris_kurus: 9, cikis_kurus: 70, toplanamayan: 0 },
    ];
    ciz(o);
    expect(within(screen.getByLabelText("USD")).getByText("Toplam giriş").nextSibling).toHaveTextContent("5,00");
    expect(within(screen.getByLabelText("Para birimi belirsiz")).getByText("Toplam çıkış").nextSibling).toHaveTextContent("0,70");
    expect(screen.getByText("1 satırın tutarı ya da yönü belli olmadığı için bu toplamlara girmedi.")).toBeInTheDocument();
    expect(screen.getAllByText("Toplam giriş")).toHaveLength(3);
  });

  it("is absent for an older server that does not send it", () => {
    const o = kopya(dosyaToplamlari);
    delete o.dosya_toplamlari;
    ciz(o);
    expect(screen.queryByText("Dosyadaki satırların toplamı")).not.toBeInTheDocument();
  });

  it("carries the fields the type declares", () => {
    expect(Object.keys(dosyaToplamlari.dosya_toplamlari[0]).sort()).toEqual(["cikis_kurus", "giris_kurus", "hareket", "para", "toplanamayan"]);
  });
});
