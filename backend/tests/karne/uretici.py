"""KURGU ekstre üreticisi: her varyant bir dosya ve o dosyanın "doğru cevabı".

Hepsi uydurmadır. Banka adı yok, gerçek kişi / şirket / IBAN yok (IBAN bilerek geçersiz: hepsi sıfır). Hiçbiri
gerçek bir bankanın dışa aktarımından kopyalanmadı; "gerçek hayatta görülebilecek düzen" varsayımlarıdır.

Doğru cevap (`Satir`) dosyadan DEĞİL, üreticinin hareket listesinden kurulur: dosyayı okuyan kod ile beklentiyi
yazan kod aynı değildir.
"""
from __future__ import annotations

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

IBAN = "TR00 0000 0000 0000 0000 0000 00"
SAHIP = "Hesap Sahibi: KURGU DENEME TİCARET A.Ş."


@dataclass(frozen=True)
class Satir:
    """Bir hareketin doğru okunuşu. `sorulmali`: dosyadan kesin okunamıyor (bozuk hücre, ters yön düzeni); doğru davranış SORMAKTIR."""

    tarih: str
    tutar_kurus: int
    yon: str                       # "income" | "expense"
    para: str
    aciklama: str
    bakiye_kurus: int | None = None
    sorulmali: bool = False


@dataclass
class Vaka:
    kimlik: str
    zorluk: str                    # bu varyant neyi sınıyor (insan için)
    dosya_adi: str
    veri: bytes
    satirlar: list[Satir]
    acilis_kurus: int | None       # None: hesap açılışı bilinmiyor (bakiye kontrolü ölçülmez)
    kapanis_kurus: int | None
    taban: str | None = "TRY"      # şirketin onaylı para birimi (yükleyen şirket Türk şirketi varsayımı)
    bilinen_hata: dict[str, str] = field(default_factory=dict)   # yalnız gerçek dosyalar için (beklenen.json)


# ── hareketler ───────────────────────────────────────────────────────────────────────────────────

# (tarih, açıklama, işaretli kuruş). Günlerin bir kısmı 12'den büyük: GG/AA sırası dosyadan belli olabilsin.
HAREKETLER: list[tuple[date, str, int]] = [
    (date(2026, 3, 2), "KURGU MÜŞTERİ ŞÇĞÜÖİ TAHSİLATI", 12_500_00),
    (date(2026, 3, 5), "KURGU KİRA ÖDEMESİ MART", -7_500_00),
    (date(2026, 3, 9), "KURGU POS GÜN SONU", 3_480_50),
    (date(2026, 3, 13), "KURGU ELEKTRİK FATURASI", -1_234_56),
    (date(2026, 3, 16), "KURGU EFT ÖDEMESİ IŞIK LTD", -250_00),
    (date(2026, 3, 20), "KURGU HAVALE GELEN İNCİ OFİS", 1_000_000_00),
    (date(2026, 3, 24), "KURGU MAAŞ ÖDEMESİ", -48_750_25),
    (date(2026, 3, 27), "KURGU HESAP İŞLETİM ÜCRETİ", -45_00),
]
ACILIS = 100_000_00

Hareket = tuple[date, str, int]


def dogru(hareketler: list[Hareket], para: str = "TRY", acilis: int = ACILIS, bakiyeli: bool = True) -> list[Satir]:
    out, b = [], acilis
    for d, a, k in hareketler:
        b += k
        out.append(Satir(d.isoformat(), abs(k), "income" if k > 0 else "expense", para, a, b if bakiyeli else None))
    return out


def kapanis(hareketler: list[Hareket], acilis: int = ACILIS) -> int:
    return acilis + sum(k for _, _, k in hareketler)


def _bakiyeler(hareketler: list[Hareket], acilis: int) -> list[int]:
    out, b = [], acilis
    for _, _, k in hareketler:
        b += k
        out.append(b)
    return out


# ── yazım ────────────────────────────────────────────────────────────────────────────────────────

def tr(k: int) -> str:
    """12345 kuruş -> '123,45'; -1234567 -> '-12.345,67'."""
    s = f"{abs(k) // 100:,}".replace(",", ".") + f",{abs(k) % 100:02d}"
    return "-" + s if k < 0 else s


def en(k: int) -> str:
    s = f"{abs(k) // 100:,}.{abs(k) % 100:02d}"
    return "-" + s if k < 0 else s


def gg(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def csv_baytlari(rows: list[list[Any]], ayirici: str = ";", kodlama: str = "utf-8-sig") -> bytes:
    out = io.StringIO()
    csv.writer(out, delimiter=ayirici, lineterminator="\r\n").writerows(rows)
    return out.getvalue().encode(kodlama)


def xlsx_baytlari(sayfalar: list[tuple[str, list[list[Any]]]]) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    for ad, rows in sayfalar:
        ws = wb.create_sheet(ad)
        for r in rows:
            ws.append(r or [None])
        for satir in ws.iter_rows():
            for h in satir:
                if isinstance(h.value, (date, datetime)):
                    h.number_format = "DD.MM.YYYY"
                elif isinstance(h.value, float):
                    h.number_format = "#,##0.00"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def ust(para: str | None = "TRY", acilis: int | None = ACILIS, yaz: Callable[[int], str] = tr) -> list[list[Any]]:
    """Başlıktan önceki banka bilgisi (3–8 satır)."""
    rows: list[list[Any]] = [["HESAP HAREKETLERİ"], [SAHIP], [f"IBAN: {IBAN}"]]
    if para:
        rows.append([f"Hesap Para Birimi: {para}"])
    rows.append(["Dönem: 01.03.2026 - 31.03.2026"])
    if acilis is not None:
        rows.append([f"Açılış Bakiyesi: {yaz(acilis)}"])
    rows.append([])
    return rows


BA_BASLIK = ["İşlem Tarihi", "Açıklama", "Borç", "Alacak", "Bakiye"]
ISARETLI_BASLIK = ["Tarih", "Açıklama", "Tutar", "Bakiye"]


def borc_alacak(h: list[Hareket] = HAREKETLER, acilis: int = ACILIS, yaz: Callable[[int], str] = tr,
                tarih: Callable[[date], Any] = gg) -> list[list[Any]]:
    return [BA_BASLIK] + [[tarih(d), a, yaz(-k) if k < 0 else "", yaz(k) if k > 0 else "", yaz(b)]
                          for (d, a, k), b in zip(h, _bakiyeler(h, acilis), strict=True)]


def isaretli(h: list[Hareket] = HAREKETLER, acilis: int = ACILIS, yaz: Callable[[int], str] = tr,
             tarih: Callable[[date], Any] = gg, baslik: list[str] = ISARETLI_BASLIK) -> list[list[Any]]:
    return [list(baslik)] + [[tarih(d), a, yaz(k), yaz(b)] for (d, a, k), b in zip(h, _bakiyeler(h, acilis), strict=True)]


def alt(h: list[Hareket] = HAREKETLER, acilis: int = ACILIS, yaz: Callable[[int], str] = tr) -> list[list[Any]]:
    return [[f"Kapanış Bakiyesi: {yaz(kapanis(h, acilis))}"]]


def _vaka(kimlik: str, zorluk: str, ad: str, veri: bytes, h: list[Hareket] = HAREKETLER, para: str = "TRY",
          acilis: int = ACILIS, bakiyeli: bool = True, satirlar: list[Satir] | None = None, **kw: Any) -> Vaka:
    return Vaka(kimlik, zorluk, ad, veri, satirlar if satirlar is not None else dogru(h, para, acilis, bakiyeli),
                acilis, kapanis(h, acilis), **kw)


# ── varyantlar ───────────────────────────────────────────────────────────────────────────────────

def vakalar() -> list[Vaka]:
    out: list[Vaka] = []
    ekle = out.append

    ekle(_vaka("csv_noktalivirgul_borc_alacak_cp1254", "noktalı virgül, cp1254, Borç/Alacak ayrı, üst bilgi, toplam satırı",
               "ekstre.csv", csv_baytlari(
                   [*ust(), *borc_alacak(),
                    ["", "TOPLAM", tr(-sum(k for *_, k in HAREKETLER if k < 0)), tr(sum(k for *_, k in HAREKETLER if k > 0)), ""],
                    *alt()], ";", "cp1254")))

    ekle(_vaka("csv_virgul_nokta_ondalik_iso", "virgül ayraç, 1,234.56, ISO tarih, İngilizce başlık", "ekstre.csv",
               csv_baytlari([["Account Currency: TRY"], [f"Opening Balance: {en(ACILIS)}"],
                             *isaretli(yaz=en, tarih=date.isoformat, baslik=["Date", "Description", "Amount", "Balance"]),
                             [f"Closing Balance: {en(kapanis(HAREKETLER))}"]], ",", "utf-8")))

    ba_harf = [["Tarih", "Açıklama", "Tutar", "B/A", "Bakiye"]] + [
        [gg(d), a, tr(abs(k)), "B" if k < 0 else "A", tr(b)]
        for (d, a, k), b in zip(HAREKETLER, _bakiyeler(HAREKETLER, ACILIS), strict=True)]
    ekle(_vaka("csv_sekme_ba_harfi", "sekme ayraç, utf-8-sig, tutar işaretsiz + B/A harfi", "ekstre.csv",
               csv_baytlari([*ust(), *ba_harf, *alt()], "\t")))

    xl = [["İşlem Tarihi", "Açıklama", "Borç", "Alacak", "Bakiye"]] + [
        [datetime.combine(d, time()), a, -k / 100 if k < 0 else None, k / 100 if k > 0 else None, b / 100]
        for (d, a, k), b in zip(HAREKETLER, _bakiyeler(HAREKETLER, ACILIS), strict=True)]
    ekle(_vaka("xlsx_sayi_hucreli", "XLSX, gerçek tarih ve sayı hücreleri, üst bilgi + alt bakiye", "ekstre.xlsx",
               xlsx_baytlari([("Hareketler", [*ust(), *xl, *alt()])])))

    ekle(_vaka("xlsx_metin_isaretli", "XLSX, her hücre metin, tek işaretli tutar", "ekstre.xlsx",
               xlsx_baytlari([("Hareketler", [*ust(), *isaretli(), *alt()])])))

    ekle(_vaka("csv_tarih_gg_aa_yy", "GG/AA/YY (iki haneli yıl, eğik çizgi)", "ekstre.csv",
               csv_baytlari([*ust(), *isaretli(tarih=lambda d: d.strftime("%d/%m/%y")), *alt()])))

    kisa: list[Hareket] = [(date(2026, 3, i), a, k) for i, (_, a, k) in zip((2, 3, 4, 5, 6, 9, 10, 11), HAREKETLER, strict=True)]
    ekle(_vaka("csv_tarih_hepsi_12_alti", "GG/AA/YYYY, bütün günler ≤12: sıra yalnız dönem satırından belli", "ekstre.csv",
               csv_baytlari([*ust(), *isaretli(kisa, tarih=lambda d: d.strftime("%d/%m/%Y")), *alt(kisa)]), h=kisa))

    ekle(_vaka("csv_tarih_saatli", "GG.AA.YYYY SS:DD:ss", "ekstre.csv",
               csv_baytlari([*ust(), *isaretli(tarih=lambda d: gg(d) + " 14:35:07"), *alt()])))

    govde = isaretli()
    ekle(_vaka("csv_devir_ve_toplam_satirlari", "tablo içinde devir satırı; dipte 'Genel Toplam' (tutarlı)", "ekstre.csv",
               csv_baytlari([*ust(acilis=None), govde[0], ["01.03.2026", "DEVREDEN BAKİYE", "", tr(ACILIS)], *govde[1:],
                             ["", "GENEL TOPLAM", tr(sum(k for *_, k in HAREKETLER)), tr(kapanis(HAREKETLER))]])))

    devirli = [govde[0], ["01.03.2026", "Önceki dönemden devir", tr(ACILIS), tr(ACILIS)], *govde[1:]]
    ekle(_vaka("csv_devir_tutarli", "devir satırında tutar sütunu da dolu (hareket değil)", "ekstre.csv",
               csv_baytlari([*ust(acilis=None), *devirli])))

    cok = []
    for i, r in enumerate(isaretli()):
        cok.append(r)
        if i in (2, 6):
            cok.append(["", f"REF KURGU-{i:04d} ikinci açıklama satırı", "", ""])
    beklenen = [Satir(s.tarih, s.tutar_kurus, s.yon, s.para,
                      s.aciklama + (f" REF KURGU-{i + 1:04d} ikinci açıklama satırı" if i + 1 in (2, 6) else ""), s.bakiye_kurus)
                for i, s in enumerate(dogru(HAREKETLER))]
    ekle(_vaka("csv_cok_satirli_aciklama_devam", "açıklama alt satıra taşıyor (tarihsiz, tutarsız devam satırı)", "ekstre.csv",
               csv_baytlari([*ust(), *cok, *alt()]), satirlar=beklenen))

    hucre_ici = isaretli()
    hucre_ici[2][1] += "\nREF KURGU-0002"
    beklenen = [Satir(s.tarih, s.tutar_kurus, s.yon, s.para, s.aciklama + (" REF KURGU-0002" if i == 1 else ""), s.bakiye_kurus)
                for i, s in enumerate(dogru(HAREKETLER))]
    ekle(_vaka("csv_hucre_ici_satir_sonu", "tırnaklı hücre içinde satır sonu", "ekstre.csv",
               csv_baytlari([*ust(), *hucre_ici, *alt()]), satirlar=beklenen))

    for kimlik, zorluk, para, satirlar, taban in (
        ("csv_usd_hesap_ust_bilgide", "USD hesap, para birimi üst bilgide", "USD", [*ust("USD"), *isaretli(), *alt()], "TRY"),
        ("csv_eur_tutar_basliginda", "EUR hesap, para birimi yalnız sütun başlığında", "EUR",
         [*ust(None), *isaretli(baslik=["Tarih", "Açıklama", "Tutar (EUR)", "Bakiye (EUR)"]), *alt()], "TRY"),
        ("csv_usd_yalniz_hesap_turunde", "USD hesap, yalnız 'Hesap Türü: Vadesiz USD' satırı söylüyor", "USD",
         [["HESAP HAREKETLERİ"], [SAHIP], ["Hesap Türü: Vadesiz USD Hesabı"], [f"Açılış Bakiyesi: {tr(ACILIS)}"], [],
          *isaretli(), *alt()], "TRY"),
    ):
        ekle(_vaka(kimlik, zorluk, "ekstre.csv", csv_baytlari(satirlar), para=para, taban=taban))

    sutunlu = [["Tarih", "Açıklama", "Tutar", "Döviz Cinsi", "Bakiye"]] + [
        [r[0], r[1], r[2], "EUR", r[3]] for r in isaretli()[1:]]
    ekle(_vaka("xlsx_eur_para_sutunu", "EUR, satır başına 'Döviz Cinsi' sütunu", "ekstre.xlsx",
               xlsx_baytlari([("EUR", [*ust(None), *sutunlu, *alt()])]), para="EUR"))

    ters = isaretli()
    ekle(_vaka("csv_ters_sirali", "yeniden eskiye sıralı", "ekstre.csv",
               csv_baytlari([*ust(), ters[0], *reversed(ters[1:]), *alt()])))

    ekle(_vaka("csv_bakiye_sutunu_yok", "bakiye sütunu yok; açılış/kapanış yalnız metinde", "ekstre.csv",
               csv_baytlari([*ust(), ["Tarih", "Açıklama", "Tutar"], *[r[:3] for r in isaretli()[1:]], *alt()]), bakiyeli=False))

    gc = [["Tarih", "Açıklama", "Giriş", "Çıkış"]] + [
        [gg(d), a, tr(k) if k > 0 else "", tr(-k) if k < 0 else ""] for d, a, k in HAREKETLER]
    ekle(_vaka("csv_giris_cikis_sutunlari", "Giriş / Çıkış sütunları, bakiye yok", "ekstre.csv",
               csv_baytlari([*ust(), *gc, *alt()]), bakiyeli=False))

    ikiz: list[Hareket] = [HAREKETLER[0], (date(2026, 3, 5), "KURGU KOMİSYON", -15_00), (date(2026, 3, 5), "KURGU KOMİSYON", -15_00),
                           *HAREKETLER[2:]]
    ekle(_vaka("csv_ayni_gun_ayni_tutar", "aynı gün, aynı tutar, aynı açıklama: iki gerçek işlem", "ekstre.csv",
               csv_baytlari([*ust(), *isaretli(ikiz), *alt(ikiz)]), h=ikiz))

    bozuk = isaretli()
    bozuk[4][2] = "-1.2E4,5O"          # okunamayan tutar hücresi ('O' harfi)
    bozuk.insert(3, ["", "", "", ""])
    bozuk.insert(6, [])
    beklenen = [Satir(s.tarih, s.tutar_kurus, s.yon, s.para, s.aciklama, s.bakiye_kurus, sorulmali=i == 3)
                for i, s in enumerate(dogru(HAREKETLER))]
    ekle(_vaka("csv_bos_ve_bozuk_satir", "boş satırlar + tutar hücresi bozuk bir satır (sorulmalı)", "ekstre.csv",
               csv_baytlari([*ust(), *bozuk, *alt()]), satirlar=beklenen))

    bozuk_tarih = isaretli()
    bozuk_tarih[4][0] = "31.02.2026"
    beklenen = [Satir(s.tarih, s.tutar_kurus, s.yon, s.para, s.aciklama, s.bakiye_kurus, sorulmali=i == 3)
                for i, s in enumerate(dogru(HAREKETLER))]
    ekle(_vaka("csv_olmayan_tarih", "takvimde olmayan tarih (31.02) — sorulmalı", "ekstre.csv",
               csv_baytlari([*ust(), *bozuk_tarih, *alt()]), satirlar=beklenen))

    def parantez(k: int) -> str:
        return f"({tr(-k)})" if k < 0 else tr(k)

    ekle(_vaka("csv_parantez_negatif", "negatif tutar parantezle", "ekstre.csv",
               csv_baytlari([*ust(), *isaretli(yaz=parantez), *alt()])))

    ekle(_vaka("csv_sondaki_eksi_ve_tl", "eksi sonda ve 'TL' hücrede: 1.234,56- TL", "ekstre.csv",
               csv_baytlari([*ust(None), *isaretli(yaz=lambda k: tr(abs(k)) + ("-" if k < 0 else "") + " TL"), *alt()])))

    neg = [BA_BASLIK] + [[r[0], r[1], ("-" + r[2]) if r[2] else "", r[3], r[4]] for r in borc_alacak()[1:]]
    ekle(_vaka("csv_borc_sutunu_eksili", "Borç sütununda tutar eksi işaretli de yazılmış", "ekstre.csv",
               csv_baytlari([*ust(), *neg, *alt()])))

    yuvarlak: list[Hareket] = [(d, a, (abs(k) // 100_00 + 1) * 100_00 * (1 if k > 0 else -1)) for d, a, k in HAREKETLER]

    def kurussuz(k: int) -> str:
        return tr(k)[:-3]

    ekle(_vaka("csv_kurussuz_binlik", "kuruşsuz yazım: 12.500 = on iki bin beş yüz", "ekstre.csv",
               csv_baytlari([*ust(yaz=kurussuz), *isaretli(yuvarlak, yaz=kurussuz), *alt(yuvarlak, yaz=kurussuz)]), h=yuvarlak))

    valor = [["Valör", "İşlem Tarihi", "Dekont No", "Açıklama", "İşlem Tutarı", "Bakiye"]] + [
        [gg(date(d.year, d.month, d.day + 1)), gg(d), f"{900001 + i}", a, tr(k), tr(b)]
        for i, ((d, a, k), b) in enumerate(zip(HAREKETLER, _bakiyeler(HAREKETLER, ACILIS), strict=True))]
    ekle(_vaka("csv_valor_ve_dekont_sutunu", "valör tarihi işlem tarihinden önce; rakamlı dekont no sütunu", "ekstre.csv",
               csv_baytlari([*ust(), *valor, *alt()])))

    yari = 4
    ekle(_vaka("xlsx_iki_sayfa_iki_donem", "XLSX'te iki sayfa (iki yarım ay), aynı hesap", "ekstre.xlsx",
               xlsx_baytlari([
                   ("Mart 1", [*ust(), *isaretli(HAREKETLER[:yari]), *alt(HAREKETLER[:yari])]),
                   ("Mart 2", [*ust(acilis=kapanis(HAREKETLER[:yari])),
                               *isaretli(HAREKETLER[yari:], acilis=kapanis(HAREKETLER[:yari])), *alt()])])))

    mt = [":20:KURGU0001", f":25:{IBAN.replace(' ', '')}", ":28C:1/1", f":60F:C260301TRY{ACILIS // 100},{ACILIS % 100:02d}"]
    for d, a, k in HAREKETLER:
        mt += [f":61:{d:%y%m%d}{d:%m%d}{'C' if k > 0 else 'D'}{abs(k) // 100},{abs(k) % 100:02d}NTRFNONREF", f":86:{a}"]
    son = kapanis(HAREKETLER)
    mt += [f":62F:C260327TRY{son // 100},{son % 100:02d}", "-"]
    ekle(_vaka("mt940_tek_hesap", "MT940 metin ekstresi", "ekstre.sta", "\r\n".join(mt).encode("utf-8"), bakiyeli=False))

    # Dosyanın kendisi tutarsız: ortadaki bir hareket dosyadan düşmüş (bozuk dışa aktarım). Okunacak satırlar doğru;
    # beklenen: bakiye kontrolü "tutmuyor" demeli (karne bunu `tutarsiz_dosya` ile ölçer).
    eksik = isaretli()
    del eksik[4]
    ekle(Vaka("csv_dosyada_satir_eksik", "dışa aktarım bir hareketi düşürmüş: bakiye kontrolü yakalamalı", "ekstre.csv",
              csv_baytlari([*ust(), *eksik, *alt()]), [s for i, s in enumerate(dogru(HAREKETLER)) if i != 3],
              ACILIS, kapanis(HAREKETLER)))

    eksik_bakiyesiz = [["Tarih", "Açıklama", "Tutar"], *[r[:3] for r in eksik[1:]]]
    ekle(Vaka("csv_dosyada_satir_eksik_bakiyesiz", "aynı kayıp, bakiye sütunu yok: yalnız açılış/kapanış metni yakalayabilir",
              "ekstre.csv", csv_baytlari([*ust(), *eksik_bakiyesiz, *alt()]),
              [Satir(s.tarih, s.tutar_kurus, s.yon, s.para, s.aciklama) for i, s in enumerate(dogru(HAREKETLER)) if i != 3],
              ACILIS, kapanis(HAREKETLER)))
    out.extend(_tuzaklar())
    return out


def _tuzaklar() -> list[Vaka]:
    """Sessizce yanlış okumaya en açık düzenler: yanlış sütunu, yanlış yönü ya da toplam satırını "okumak" kolaydır."""
    out: list[Vaka] = []
    ekle = out.append
    h = HAREKETLER

    for kimlik, zorluk, baslik, giris, cikis in (
        ("csv_yon_sozcukle_gelen_giden", "tutar işaretsiz; yön 'İşlem Yönü' sütununda Gelen/Giden", "İşlem Yönü", "Gelen", "Giden"),
        ("csv_yon_sozcukle_alacak_borc", "tutar işaretsiz; yön 'Borç/Alacak' sütununda sözcükle", "Borç/Alacak", "Alacak", "Borç"),
        ("csv_yon_dc_harfi", "tutar işaretsiz; yön 'D/C' sütununda (İngilizce harfler)", "D/C", "C", "D"),
    ):
        rows = [["Tarih", "Açıklama", "Tutar", baslik]] + [[gg(d), a, tr(abs(k)), giris if k > 0 else cikis] for d, a, k in h]
        ekle(_vaka(kimlik, zorluk, "ekstre.csv", csv_baytlari([*ust(), *rows, *alt()]), bakiyeli=False))

    uc = [r[:3] for r in isaretli()[1:]]
    for kimlik, baslik in (("csv_toplam_satiri_tarihli", "Dönem Toplamı"), ("csv_toplam_satiri_serbest_ad", "Ay Sonu Net Hareket")):
        rows = [ISARETLI_BASLIK[:3], *uc, ["31.03.2026", baslik, tr(sum(k for *_, k in h))]]
        ekle(_vaka(kimlik, f"dipte TARİHLİ toplam satırı ('{baslik}'), bakiye sütunu yok", "ekstre.csv",
                   csv_baytlari([*ust(), *rows, *alt()]), bakiyeli=False))

    devir = [ISARETLI_BASLIK[:3], ["01.03.2026", "DEVİR", tr(ACILIS)], *uc]
    ekle(_vaka("csv_devir_bakiyesiz", "tarihli 'DEVİR' satırı, bakiye sütunu yok", "ekstre.csv",
               csv_baytlari([*ust(acilis=None), *devir, *alt()]), bakiyeli=False))

    fx = [["Tarih", "Açıklama", "Tutar", "Kur", "TL Karşılığı", "Bakiye"]] + [
        [gg(d), a, tr(k), "38,0000", tr(k * 38), tr(b)] for (d, a, k), b in zip(h, _bakiyeler(h, ACILIS), strict=True)]
    ekle(_vaka("csv_usd_tl_karsiligi_sutunu", "USD hesap; yanında 'Kur' ve 'TL Karşılığı' sütunu", "ekstre.csv",
               csv_baytlari([*ust("USD"), *fx, *alt()]), para="USD"))
    fx2 = [["Tarih", "Açıklama", "TL Karşılığı", "Tutar", "Bakiye"]] + [[r[0], r[1], r[4], r[2], r[5]] for r in fx[1:]]
    ekle(_vaka("csv_usd_tl_karsiligi_once", "aynısı, 'TL Karşılığı' sütunu 'Tutar'dan önce", "ekstre.csv",
               csv_baytlari([*ust("USD"), *fx2, *alt()]), para="USD"))

    for kimlik, zorluk, satir in (
        ("csv_usd_dolar_sozcugu", "para birimi yalnız sözcükle: '(Dolar)'", "Hesap Türü: Döviz Tevdiat Hesabı (Dolar)"),
        ("csv_usd_hic_yazmiyor", "USD hesap; dosyanın hiçbir yerinde para birimi yok", None),
    ):
        ustu = [["HESAP HAREKETLERİ"], [SAHIP], *([[satir]] if satir else []), [f"Açılış Bakiyesi: {tr(ACILIS)}"], []]
        ekle(_vaka(kimlik, zorluk, "ekstre.csv", csv_baytlari([*ustu, *isaretli(), *alt()]), para="USD"))

    iki_bakiye = [["Tarih", "Açıklama", "Tutar", "Kullanılabilir Bakiye", "Bakiye"]] + [
        [r[0], r[1], r[2], tr(b + 50_000_00), r[3]] for r, b in zip(isaretli()[1:], _bakiyeler(h, ACILIS), strict=True)]
    ekle(_vaka("csv_kullanilabilir_bakiye_sutunu", "'Kullanılabilir Bakiye' (limit dahil) asıl bakiyeden önce",
               "ekstre.csv", csv_baytlari([*ust(), *iki_bakiye, *alt()])))

    def nokta(k: int) -> str:
        return ("-" if k < 0 else "") + f"{abs(k) // 100}.{abs(k) % 100:02d}"

    ekle(_vaka("csv_noktali_ondalik_binliksiz", "noktalı virgül CSV, ondalık NOKTA, binlik ayraç yok", "ekstre.csv",
               csv_baytlari([*ust(yaz=nokta), *isaretli(yaz=nokta), *alt(yaz=nokta)])))

    ekle(_vaka("csv_binlik_bosluk", "binlik ayraç boşluk: 1 234,50", "ekstre.csv",
               csv_baytlari([*ust(), *isaretli(yaz=lambda k: tr(k).replace(".", " ")), *alt()])))

    aylar = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
    ekle(_vaka("csv_tarih_ay_adiyla", "tarih ay adıyla: 02 Mart 2026", "ekstre.csv",
               csv_baytlari([*ust(), *isaretli(tarih=lambda d: f"{d.day:02d} {aylar[d.month - 1]} {d.year}"), *alt()])))

    ekle(_vaka("csv_tarih_abd_sirasi", "İngilizce dosya, AA/GG/YYYY", "ekstre.csv",
               csv_baytlari([["Account Currency: TRY"], [f"Opening Balance: {en(ACILIS)}"],
                             *isaretli(yaz=en, tarih=lambda d: d.strftime("%m/%d/%Y"),
                                       baslik=["Date", "Description", "Amount", "Balance"]),
                             [f"Closing Balance: {en(kapanis(h))}"]], ",", "utf-8")))

    ekle(_vaka("csv_bakiye_ab_ekli", "bakiye hücresinde A/B eki: 100.000,00 A", "ekstre.csv",
               csv_baytlari([*ust(), ISARETLI_BASLIK, *[[*r[:3], r[3] + " A"] for r in isaretli()[1:]], *alt()])))

    ekle(_vaka("csv_utf16_sekme", "UTF-16, sekme ayraç", "ekstre.csv",
               csv_baytlari([*ust(), *isaretli(), *alt()], "\t", "utf-16")))

    altli = [*ust(), *isaretli(), [], [f"Toplam Borç: {tr(-sum(k for *_, k in h if k < 0))}"],
             [f"Toplam Alacak: {tr(sum(k for *_, k in h if k > 0))}"], *alt(), ["Bu belge bilgi amaçlıdır."]]
    ekle(_vaka("csv_dipte_bilgi_blogu", "dipte 'Toplam Borç/Alacak' ve bilgi satırları", "ekstre.csv", csv_baytlari(altli)))

    yuvarlak: list[Hareket] = [(d, a, (abs(k) // 100_00 + 1) * 100_00 * (1 if k > 0 else -1)) for d, a, k in h]
    ekle(_vaka("csv_ingilizce_kurussuz", "İngilizce, binlik virgül, kuruş yok: '12,600'", "ekstre.csv",
               csv_baytlari([["Account Currency: TRY"],
                             *isaretli(yuvarlak, yaz=lambda k: en(k)[:-3], tarih=date.isoformat,
                                       baslik=["Date", "Description", "Amount", "Balance"])], ",", "utf-8"), h=yuvarlak))

    ekle(_vaka("csv_turkce_baslik_ingilizce_sayi", "Türkçe başlık, 1,234.56 sayı, noktalı virgül", "ekstre.csv",
               csv_baytlari([*ust(yaz=en), *isaretli(yaz=en), *alt(yaz=en)])))

    # Kart özeti: harcama ARTI, karta yapılan ödeme EKSİ. Banka hesabının tersi; yön tahmin edilmemeli, sorulmalı.
    kart = [["Tarih", "Açıklama", "Tutar"]] + [[gg(d), a, tr(-k)] for d, a, k in h]
    ekle(_vaka("csv_kredi_karti_harcama_arti", "kredi kartı özeti: harcama artı, ödeme eksi yazılı", "ekstre.csv",
               csv_baytlari([["KREDİ KARTI HESAP ÖZETİ"], [SAHIP], ["Kart No: **** **** **** 0000"], [], *kart]),
               satirlar=[Satir(s.tarih, s.tutar_kurus, s.yon, s.para, s.aciklama, sorulmali=True) for s in dogru(h, bakiyeli=False)]))

    iki = [["Tarih", "Açıklama", "Tutar", "Para Birimi"]] + [
        [gg(d), a, tr(k), "USD" if i % 2 else "TL"] for i, (d, a, k) in enumerate(h)]
    out.append(Vaka("csv_iki_para_birimi_tek_dosya", "aynı dosyada TL ve USD satırları (sütunla belli)", "ekstre.csv",
                    csv_baytlari(iki),
                    [Satir(s.tarih, s.tutar_kurus, s.yon, "USD" if i % 2 else "TRY", s.aciklama)
                     for i, s in enumerate(dogru(h, bakiyeli=False))], None, None))

    # Yönü sütundan belli (Giriş/Çıkış) dosyada tarihli toplam / devir satırları: yön sorusu onları saklamaz.
    gc = [["Tarih", "Açıklama", "Giriş", "Çıkış"]] + [[gg(d), a, tr(k) if k > 0 else "", tr(-k) if k < 0 else ""] for d, a, k in h]
    giris, cikis = tr(sum(k for *_, k in h if k > 0)), tr(-sum(k for *_, k in h if k < 0))
    for kimlik, zorluk, ekler in (
        ("csv_gc_toplam_satiri_tarihli", "Giriş/Çıkış; dipte tarihli 'Toplam Giriş' / 'Toplam Çıkış'",
         [["31.03.2026", "Toplam Giriş", giris, ""], ["31.03.2026", "Toplam Çıkış", "", cikis]]),
        ("csv_gc_toplam_satiri_serbest_ad", "Giriş/Çıkış; tarihli, alışılmadık adlı toplam satırları",
         [["31.03.2026", "Aylık Gelen Özeti", giris, ""], ["31.03.2026", "Aylık Giden Özeti", "", cikis]]),
    ):
        ekle(_vaka(kimlik, zorluk, "ekstre.csv", csv_baytlari([*ust(), *gc, *ekler, *alt()]), bakiyeli=False))
    ekle(_vaka("csv_gc_devir_satiri", "Giriş/Çıkış; başta tarihli 'Devir Bakiyesi' satırı Giriş sütununda", "ekstre.csv",
               csv_baytlari([*ust(acilis=None), gc[0], ["01.03.2026", "Devir Bakiyesi", tr(ACILIS), ""], *gc[1:], *alt()]),
               bakiyeli=False))
    ekle(_vaka("csv_gc_devreden_bakiye", "Giriş/Çıkış; tarihli 'Devreden Bakiye' satırı", "ekstre.csv",
               csv_baytlari([*ust(acilis=None), gc[0], ["01.03.2026", "Devreden Bakiye", tr(ACILIS), ""], *gc[1:], *alt()]),
               bakiyeli=False))
    out.append(Vaka("csv_gc_toplam_bakiye_beyansiz", "tarihli toplam satırları; dosya açılış/kapanış bakiyesi de yazmıyor", "ekstre.csv",
                    csv_baytlari([*ust(acilis=None), *gc, ["31.03.2026", "Aylık Gelen Özeti", giris, ""],
                                  ["31.03.2026", "Aylık Giden Özeti", "", cikis]]),
                    dogru(h, bakiyeli=False), None, None))
    out.extend(_ad_tuzaklari(gc))
    return out


# Hareket OLMAYAN satırların az bilinen adları: (vaka eki, ad, satır başta mı dipte mi).
AD_TUZAKLARI: tuple[tuple[str, str, str], ...] = (
    ("onceki_ekstre_bakiyesi", "Önceki Ekstre Bakiyesi", "bas"),
    ("devir_eden_bakiye", "Devir Eden Bakiye", "bas"),
    ("onceki_hesap_ozeti_bakiyesi", "Önceki Hesap Özeti Bakiyesi", "bas"),
    ("onceki_sayfadan_nakil", "Önceki sayfadan nakil", "bas"),
    ("beginning_balance", "Beginning Balance", "bas"),
    ("opening_balance_as_of", "Opening Balance as of 01.03.2026", "bas"),
    ("balance_bf", "BALANCE B/F", "bas"),
    ("carried_forward", "Carried Forward", "dip"),
    ("balance_carried_forward", "Balance Carried Forward", "dip"),
    ("sonraki_sayfaya_nakil", "Sonraki sayfaya nakil", "dip"),
    ("ending_balance", "Ending Balance", "dip"),
    ("closing_balance_try", "Closing Balance TRY", "dip"),
    ("ekstre_bakiyesi", "Ekstre Bakiyesi", "dip"),
    ("kullanilabilir_bakiye", "Kullanılabilir Bakiye", "dip"),
)

# Aynı sözcükleri taşıyan GERÇEK hareketler: hepsi sorusuz kabul edilmeli.
BENZER_HAREKETLER: list[tuple[date, str, int]] = [
    (date(2026, 3, 2), "Önceki ekstre bakiyesi ödemesi KURGU LTD", -4_120_00),
    (date(2026, 3, 3), "Kredi kartı ekstre ödemesi", -2_345_67),
    (date(2026, 3, 4), "KURGU FORWARD LOJİSTİK navlun", -1_810_00),
    (date(2026, 3, 5), "Evden eve nakil ücreti", -6_400_00),
    (date(2026, 3, 6), "KURGU BALANCE PİLATES üyelik", 950_00),
    (date(2026, 3, 9), "Devir eden abonelik bedeli", -129_90),
    (date(2026, 3, 13), "Kapanış organizasyonu KURGU", 7_777_00),
    (date(2026, 3, 16), "Carry Cargo KURGU taşıma", -615_25),
    (date(2026, 3, 17), "Balance payment invoice KURGU", 3_301_10),
    (date(2026, 3, 18), "Opening ceremony KURGU çiçek", -480_00),
    (date(2026, 3, 19), "Page KURGU matbaa", -222_00),
    (date(2026, 3, 20), "Nakil", -1_050_00),
    (date(2026, 3, 23), "Önceki dönem borcu", -3_015_00),
    (date(2026, 3, 24), "Hesap kapanışı", -88_40),
    (date(2026, 3, 25), "KURGU FORWARD HOLDING tahsilat", 11_111_00),
    (date(2026, 3, 26), "Previous KURGU stüdyo", -340_00),
    (date(2026, 3, 27), "Kullanılabilir alan kirası", 2_500_00),
]


def _ad_tuzaklari(gc: list[list[Any]]) -> list[Vaka]:
    out: list[Vaka] = []
    for ek, ad, yer in AD_TUZAKLARI:
        bas = [["01.03.2026", ad, tr(ACILIS), ""]] if yer == "bas" else []
        dip = [["31.03.2026", ad, tr(kapanis(HAREKETLER)), ""]] if yer == "dip" else []
        out.append(_vaka(f"csv_ad_{ek}", f"Giriş/Çıkış, bakiye sütunu yok; tarihli '{ad}' satırı", "ekstre.csv",
                         csv_baytlari([*ust(acilis=None), gc[0], *bas, *gc[1:], *dip]), bakiyeli=False))
    b = BENZER_HAREKETLER
    satirlar = [[gg(d), a, tr(k) if k > 0 else "", tr(-k) if k < 0 else ""] for d, a, k in b]
    out.append(_vaka("csv_ad_benzeri_gercek_hareketler", "adında devir/bakiye/nakil/forward geçen gerçek hareketler sorulmamalı",
                     "ekstre.csv", csv_baytlari([*ust(), gc[0], *satirlar, *alt(b)]), h=b, bakiyeli=False))
    return out
