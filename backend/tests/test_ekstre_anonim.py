"""`tools/ekstre_anonim`: gerçek bir ekstreyi paylaşılabilir yapan yerel araç.

Sınananlar (hepsi mevcut uydurma ekstre fixture'larıyla; ağ yok, model yok, Redis yok):
  - dosya yapısı korunur: kayıt ve alan sayısı, boş satırlar, ayraç, kodlama, BOM, satır sonu, başlık satırı, özet etiketleri;
  - gerçek ad ve IBAN çıktıda hiç geçmez; maskelenen her sözcük çıktıda yoktur;
  - bakiye zinciri tutar (tutar ölçeği 1 iken de, rastgele ölçekle de): açılış + hareketler = kapanış, kuruşu kuruşuna;
  - ürünün kendi okuyucusu girdi ve çıktıda aynı sonucu verir (satır sayısı, yön dağılımı, bekletme, bakiye kanıtı).
"""
from __future__ import annotations

import re
import sys
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import pytest
from openpyxl import load_workbook

KOK = Path(__file__).resolve().parents[2]
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

from tools.ekstre_anonim import cli, csv_io, kontrol, sayi
from tools.ekstre_anonim.metin import Maskeleyici, Rapor, Takma
from tools.ekstre_anonim.sozluk import KORUNAN, TUZEL, katla

FIX = Path(__file__).resolve().parent / "fixtures"
BICIM = FIX / "banka_bicimleri"
GERCEK = FIX / "gercek_dosya_sekilleri"
PROVA = FIX / "prova2"
SENTETIK = FIX / "ekstre_sentetik"

# yapı + metin testleri için: her türden birkaç dosya (hızlı; okuyucusuz)
YAPI = [
    BICIM / "ziraat_benzeri_cp1254_borc_alacak.csv", BICIM / "qnb_benzeri_sekme_ba_bayragi.csv",
    BICIM / "garanti_benzeri_utf8bom_tek_isaretli.csv", BICIM / "yapikredi_benzeri_virgul_ayracli.csv",
    BICIM / "yeniden_eskiye_sira_bakiyeli.csv", BICIM / "altbilgi_toplam_ve_kapanis.csv", BICIM / "cok_satirli_aciklama_csv.csv",
    BICIM / "isbank_benzeri_xlsx_tek_isaretli.xlsx", BICIM / "akbank_benzeri_xlsx_excel_seri_saat.xlsx",
    BICIM / "cok_satirli_aciklama_xlsx.xlsx", BICIM / "muhasebe_muavin_102_borc_alacak.csv", BICIM / "bos_ekstre_hareket_yok.csv",
    BICIM / "doviz_hesabi_usd_nokta_ondalik.csv", BICIM / "kodlama_iso_8859_9.csv", BICIM / "tarih_gg_aa_yyyy_egik_cizgi.csv",
    PROVA / "banka-tl-ekstre.csv", PROVA / "karisik-ekstre.csv",
    GERCEK / "banka_csv_cp1254_sonda_eksi.csv", GERCEK / "banka_xlsx_ust_blok_toplam.xlsx", GERCEK / "banka_xlsx_iki_satirli_baslik.xlsx",
    GERCEK / "muavin_borc_alacak_bakiye.csv", GERCEK / "banka_xlsx_metin_hucreler.xlsx",
    SENTETIK / "kodlama_utf16le_bom.csv", SENTETIK / "kodlama_utf16be_bom.csv", SENTETIK / "ayirici_boru.csv",
    SENTETIK / "ayirici_hepsi_tirnakli_lf.csv", SENTETIK / "ayirici_cr_satir_sonu.csv", SENTETIK / "bakiye_negatif_parantez.csv",
    SENTETIK / "bakiye_negatif_sonda_eksi.csv", SENTETIK / "bakiye_zincir_kopuk_tek_satir.csv", SENTETIK / "banka_ziraat_xlsx.xlsx",
    SENTETIK / "banka_garanti_csv.csv", SENTETIK / "isaretci_ba.csv", SENTETIK / "bakiye_ters_siralama_borc_alacak.csv",
]
YAPI = list(filter(Path.exists, YAPI))

# okuyucu karşılaştırması için (her okuma birkaç saniye sürer): ters sıra, B/A bayrağı, xlsx, muavin, uzun prova dosyası
OKUYUCU = [
    BICIM / "ziraat_benzeri_cp1254_borc_alacak.csv", BICIM / "qnb_benzeri_sekme_ba_bayragi.csv",
    BICIM / "yeniden_eskiye_sira_bakiyeli.csv", BICIM / "isbank_benzeri_xlsx_tek_isaretli.xlsx",
    BICIM / "muhasebe_muavin_102_borc_alacak.csv", PROVA / "banka-tl-ekstre.csv",
    BICIM / "altbilgi_toplam_ve_kapanis.csv", BICIM / "okunamayan_tutar_satiri.csv",
    GERCEK / "muavin_borc_alacak_bakiye.csv", SENTETIK / "sayi_giden_gelen_tutar_bakiyeli.csv",     # defter işareti, 3 haneli dolgu
]
OKUYUCU = sorted(set(filter(Path.exists, OKUYUCU)))


def kimlik(p: Path) -> str:
    return p.name


def calistir(girdi: Path, tmp: Path, **kw) -> tuple[Path, Rapor, str]:
    cikti = tmp / f"cikti{girdi.suffix}"
    rapor, metin, _n, _y = cli.calistir(girdi, cikti, tohum=kw.pop("tohum", "test"), **kw)
    return cikti, rapor, metin


def metinler(yol: Path) -> list[str]:
    """Dosyadaki tüm hücre metinleri (csv: alanlar; xlsx: her hücrenin metin hali, sayfa adları dahil)."""
    if yol.suffix == ".xlsx":
        out: list[str] = []
        for ws in load_workbook(yol):
            out.append(ws.title)
            out += [str(c.value) for row in ws.iter_rows() for c in row if c.value is not None]
        return out
    return [a for k in csv_io.ayristir(yol.read_bytes()).kayitlar for a in k.alanlar]


def sozcukler(metin: str) -> set[str]:
    return {katla(w) for w in re.findall(r"[^\W\d_]+", metin)}


# ── CSV bayt bayt ────────────────────────────────────────────────────────────────────────────────────────

def test_csv_okuyup_yazmak_bayt_bayt_ayni() -> None:
    """Hiçbir hücre değişmezse çıktı girdiyle aynıdır: tırnak düzeni, satır sonları, BOM, boş satırlar, kodlama."""
    # Yalnız depodaki CSV'ler ve adıyla bilinen MT940 metinleri: başka bir testin koşu sırasında fixtures altına
    # bıraktığı dosya (CI'da "Açıklamalar.txt") bu testi koşu sırasına bağlı kılıyordu.
    dosyalar = [*FIX.rglob("*.csv"), *FIX.rglob("mt940*.txt")]
    assert len(dosyalar) > 50
    for p in dosyalar:
        veri = p.read_bytes()
        assert csv_io.yaz(csv_io.ayristir(veri)) == veri, p.name


# ── Yapı korunur ─────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("girdi", YAPI, ids=kimlik)
def test_yapi_korunur(girdi: Path, tmp_path: Path) -> None:
    cikti, _rapor, _ = calistir(girdi, tmp_path, gun=0)
    if girdi.suffix == ".xlsx":
        a, b = load_workbook(girdi), load_workbook(cikti)
        assert len(a.worksheets) == len(b.worksheets)
        for wa, wb in zip(a.worksheets, b.worksheets, strict=True):
            assert (wa.max_row, wa.max_column) == (wb.max_row, wb.max_column)
            assert wa.merged_cells.ranges == wb.merged_cells.ranges
            for ra, rb in zip(wa.iter_rows(), wb.iter_rows(), strict=True):
                for ca, cb in zip(ra, rb, strict=True):
                    assert (ca.value is None) == (cb.value is None), (girdi.name, ca.coordinate)   # boş hücre boş kalır, dolu dolu
                    assert ca.number_format == cb.number_format
                    if isinstance(ca.value, (int, float)) and not isinstance(ca.value, bool):
                        assert isinstance(cb.value, (int, float)), (girdi.name, ca.coordinate)      # sayı sayı kalır
        return
    a, b = csv_io.ayristir(girdi.read_bytes()), csv_io.ayristir(cikti.read_bytes())
    assert (a.ayrac, a.kodlama, a.bom) == (b.ayrac, b.kodlama, b.bom)
    assert len(a.kayitlar) == len(b.kayitlar)
    for i, (ka, kb) in enumerate(zip(a.kayitlar, b.kayitlar, strict=True)):
        assert ka.sonu == kb.sonu, (girdi.name, i)                                   # satır sonu
        assert len(ka.alanlar) == len(kb.alanlar), (girdi.name, i)                   # alan sayısı
        assert ka.tirnakli == kb.tirnakli, (girdi.name, i)                           # tırnak düzeni
        assert [x == "" for x in ka.alanlar] == [x == "" for x in kb.alanlar], (girdi.name, i)   # boş hücreler / boş satırlar


def test_ozet_ve_devir_etiketleri_aynen_kalir(tmp_path: Path) -> None:
    cikti, _, _ = calistir(BICIM / "altbilgi_toplam_ve_kapanis.csv", tmp_path)
    cikan = "\n".join(metinler(cikti))
    for etiket in ("Toplam Borç", "Toplam Alacak", "Genel Toplam", "Kapanış Bakiyesi", "Sayfa 1 / 1"):
        assert etiket in cikan, etiket



def test_baslik_satiri_ve_islem_turu_sozcukleri_aynen(tmp_path: Path) -> None:
    cikti, _, _ = calistir(GERCEK / "banka_csv_cp1254_sonda_eksi.csv", tmp_path)
    t = csv_io.ayristir(cikti.read_bytes())
    asil = csv_io.ayristir((GERCEK / "banka_csv_cp1254_sonda_eksi.csv").read_bytes())
    basliklar = [k.alanlar for k in asil.kayitlar if "Dekont No" in k.alanlar]
    assert basliklar and basliklar[0] in [k.alanlar for k in t.kayitlar]
    cikan = "\n".join(a for k in t.kayitlar for a in k.alanlar)
    for s in ("HAVALE", "POS", "TAHSILAT"):
        assert s in cikan


# ── Gerçek ad ve IBAN çıktıda yok ────────────────────────────────────────────────────────────────────────

GERCEK_ADLAR = ("Alfa", "Beta", "Gamma", "Delta", "ANADOLU", "LEZZET", "Yilmaz", "Kurgu", "Ornek", "ÖRNEK", "Gayrimenkul", "Yazilim")


@pytest.mark.parametrize("girdi", YAPI, ids=kimlik)
def test_gercek_ad_ve_iban_cikmaz(girdi: Path, tmp_path: Path) -> None:
    cikti, rapor, _ = calistir(girdi, tmp_path)
    girdi_metni = "\n".join(metinler(girdi))
    cikan = "\n".join(metinler(cikti))
    cikan_sozcukler = sozcukler(cikan)
    # maskelenen her sözcük çıktıda yok
    ortak = rapor.adlar & cikan_sozcukler
    assert not ortak, (girdi.name, ortak)
    # girdideki her IBAN çıktıda yok (boşluklu ya da bitişik)
    for iban in re.findall(r"\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", girdi_metni):
        assert re.sub(r"\s", "", iban) not in re.sub(r"\s", "", cikan), (girdi.name, "IBAN")
    # bilinen uydurma gerçek adlar: girdide varsa çıktıda yok
    for ad in GERCEK_ADLAR:
        if katla(ad) in sozcukler(girdi_metni) and katla(ad) not in {katla(x) for x in KORUNAN | TUZEL}:
            assert katla(ad) not in cikan_sozcukler, (girdi.name, ad)
    # girdideki 7+ haneli rakam dizileri (IBAN dışındaki numaralar) çıktıda yok
    for dizi in set(re.findall(r"(?<![\d.,])\d{7,}(?![\d.,])", girdi_metni)):
        assert dizi not in cikan, (girdi.name, "rakam dizisi")


def test_ayni_karsi_taraf_ayni_takma_adi_alir(tmp_path: Path) -> None:
    cikti, _, _ = calistir(PROVA / "banka-tl-ekstre.csv", tmp_path)
    asil = [k.alanlar for k in csv_io.ayristir((PROVA / "banka-tl-ekstre.csv").read_bytes()).kayitlar]
    yeni = [k.alanlar for k in csv_io.ayristir(cikti.read_bytes()).kayitlar]
    esler: dict[str, set[str]] = {}
    for a, b in zip(asil, yeni, strict=True):
        if len(a) > 1 and "ÖRNEK MARKET ZİNCİRİ A.Ş." in a[1]:
            esler.setdefault(a[1], set()).add(b[1])
    kume = esler["Gelen havale - ÖRNEK MARKET ZİNCİRİ A.Ş."]
    assert len(kume) == 1                                  # aynı açıklama her seferinde aynı takma metin
    ad = next(iter(kume))
    assert ad.startswith("Gelen havale - ") and ad.endswith(" A.Ş.") and "ÖRNEK" not in ad


def test_iban_biciminde_ama_gercek_degil() -> None:
    t = Takma("a")
    for ham in ("TR33 0006 1005 1978 6457 8413 26", "TR330006100519786457841326"):
        yeni = t.iban(ham)
        assert len(yeni) == len(ham) and yeni != ham
        assert [c.isspace() for c in yeni] == [c.isspace() for c in ham]
        assert yeni[:2] == "TR" and yeni.replace(" ", "")[4:9] == "00000"                     # atanmış bir banka kodu değil
        k = yeni.replace(" ", "")
        assert int("".join(str(int(c, 36)) for c in k[4:] + k[:4])) % 97 == 1               # biçim ve kontrol hanesi geçerli
    ilk = t.iban("TR33 0006 1005 1978 6457 8413 26")
    ikinci = t.iban("TR33 0006 1005 1978 6457 8413 26")
    assert ilk == ikinci                                                                # aynı IBAN hep aynı takma değeri alır


def test_numara_eposta_telefon_degisir_islem_sozcukleri_kalir() -> None:
    r = Rapor()
    m = Maskeleyici(Takma("a"), r, carpan=Decimal(1), gun=0)
    s = m.metin("HAVALE Ahmet Yilmaz ahmet@firma.com 0532 123 45 67 FT26076 TC 12345678901 EFT MAAŞ KDV SGK POS")
    assert "ahmet" not in s.lower() and "firma" not in s and "0532 123 45 67" not in s and "FT26076" not in s and "12345678901" not in s
    assert s.startswith("HAVALE ") and s.endswith(" EFT MAAŞ KDV SGK POS")
    assert re.search(r"\b0\d{3} \d{3} \d{2} \d{2}\b", s)                                   # telefon biçimi korunur
    assert r.sayac["eposta"] == 1 and r.sayac["telefon"] == 1


def test_belirsiz_olan_maskelenir_ve_listelenir(tmp_path: Path) -> None:
    g = tmp_path / "e.csv"
    g.write_bytes("Tarih;Açıklama;Tutar;Bakiye;Etiket\n01.03.2026;Kart 1234 ödeme;-10,00;90,00;98765\n02.03.2026;HAVALE;5,00;95,00;55\n".encode())
    cikti, rapor, metin = calistir(g, tmp_path)
    assert "98765" not in "\n".join(metinler(cikti)) and "1234" not in "\n".join(metinler(cikti))
    assert any("4 haneli" in n for *_, n in rapor.supheli) and "ŞÜPHELİ" in metin
    assert any("tanınmayan sütun" in n for *_, n in rapor.supheli)


def test_koru_sozcugu_ad_sayilmaz(tmp_path: Path) -> None:
    g = tmp_path / "e.csv"
    g.write_bytes("Tarih;Açıklama;Tutar;Bakiye\n01.03.2026;Zeytinyagi alimi Mehmet;-10,00;90,00\n".encode())
    cikti, _, _ = calistir(g, tmp_path, koru=["zeytinyagi"])
    s = "\n".join(metinler(cikti))
    assert "Zeytinyagi alimi" in s and "Mehmet" not in s


# ── Tutarlar ve bakiye zinciri ───────────────────────────────────────────────────────────────────────────

def test_tutar_olcegi_1_tutarlari_oldugu_gibi_birakir(tmp_path: Path) -> None:
    for girdi in (BICIM / "ziraat_benzeri_cp1254_borc_alacak.csv", BICIM / "isbank_benzeri_xlsx_tek_isaretli.xlsx", BICIM / "qnb_benzeri_sekme_ba_bayragi.csv"):
        cikti, _, _ = calistir(girdi, tmp_path, olcek="1")
        sayilar = lambda p: [x for x in metinler(p) if re.fullmatch(r"[-+(]?[\d.,]+[)-]?( [AB])?", x.strip()) and not re.fullmatch(r"\d{1,2}\.\d{2}\.\d{4}", x.strip())]  # noqa: E731
        assert sayilar(girdi) == sayilar(cikti), girdi.name


def _zincir_csv(yol: Path) -> tuple[list[tuple[Decimal, Decimal]], int]:
    """(tutar, bakiye) çiftleri: ziraat benzeri düzen (Borç, Alacak, Bakiye sütunları 3,4,5)."""
    satirlar = [k.alanlar for k in csv_io.ayristir(yol.read_bytes()).kayitlar]
    tablo = [r for r in satirlar if len(r) >= 6 and re.fullmatch(r"\d\d\.\d\d\.\d{4}", r[0])]
    out = []
    for r in tablo:
        borc, alacak, bakiye = (sayi.oku_tutar(x) for x in (r[3], r[4], r[5]))
        tutar = (alacak.deger if alacak else Decimal(0)) - (borc.deger if borc else Decimal(0))
        assert bakiye is not None
        out.append((tutar, bakiye.deger))
    return out, len(satirlar)


@pytest.mark.parametrize("olcek", ["rastgele", "0.37", "2.5", "1.3333"])
def test_bakiye_zinciri_kurusu_kurusuna_tutar(olcek: str, tmp_path: Path) -> None:
    cikti, _, _ = calistir(BICIM / "ziraat_benzeri_cp1254_borc_alacak.csv", tmp_path, olcek=olcek, gun=-30)
    cift, _ = _zincir_csv(cikti)
    assert len(cift) == 4
    for (_t1, b1), (t2, b2) in pairwise(cift):
        assert b2 == b1 + t2, (olcek, cift)
    # başlıktaki açılış/kapanış ve toplam satırı aynı değerlere çekildi
    yeni = {k.alanlar[0]: k.alanlar for k in csv_io.ayristir(cikti.read_bytes()).kayitlar if k.alanlar and k.alanlar[0] == "TOPLAM"}
    tablo = [k.alanlar for k in csv_io.ayristir(cikti.read_bytes()).kayitlar if len(k.alanlar) >= 6 and re.fullmatch(r"\d\d\.\d\d\.\d{4}", k.alanlar[0])]
    cikis = sum((sayi.oku_tutar(r[3]).deger for r in tablo if r[3]), Decimal(0))
    giris = sum((sayi.oku_tutar(r[4]).deger for r in tablo if r[4]), Decimal(0))
    top = yeni["TOPLAM"]
    assert sayi.oku_tutar(top[3]).deger == cikis and sayi.oku_tutar(top[4]).deger == giris


def test_ters_sirali_ve_bayrakli_ekstrede_zincir_tutar(tmp_path: Path) -> None:
    cikti, _, _ = calistir(BICIM / "yeniden_eskiye_sira_bakiyeli.csv", tmp_path, olcek="1.7")
    satirlar = [k.alanlar for k in csv_io.ayristir(cikti.read_bytes()).kayitlar if re.fullmatch(r"\d\d\.\d\d\.\d{4}", k.alanlar[0])]
    # en yeni üstte: her satırın bakiyesi = altındaki satırın bakiyesi + kendi tutarı
    for ust, alt in pairwise(satirlar):
        assert sayi.oku_tutar(ust[3]).deger == sayi.oku_tutar(alt[3]).deger + sayi.oku_tutar(ust[2]).deger



def test_gun_kaydirma_yazimi_korur(tmp_path: Path) -> None:
    cikti, _, _ = calistir(BICIM / "tarih_gg_aa_yyyy_egik_cizgi.csv", tmp_path, gun=40)
    a = [x for x in metinler(BICIM / "tarih_gg_aa_yyyy_egik_cizgi.csv") if re.fullmatch(r"\d\d/\d\d/\d{4}", x)]
    b = [x for x in metinler(cikti) if re.fullmatch(r"\d\d/\d\d/\d{4}", x)]
    assert a and len(a) == len(b) and not set(a) & set(b)
    assert sayi.kaydir_tarih_metni("16.03.2026", 20) == "05.04.2026"
    assert sayi.kaydir_tarih_metni("1/3/2026", 30) == "31/3/2026"
    assert sayi.kaydir_tarih_metni("2026-03-16 14:32", -16) == "2026-02-28 14:32"
    assert sayi.kaydir_tarih_metni("31.02.2026", 1) is None


def test_sayi_yazimi_korunur() -> None:
    for ham, yeni in (("1.234,56", "1.851,84"), ("-750,00", "-1125,00"), ("7.500,00-", "11.250,00-"), ("(1.500,00)", "(2.250,00)"),
                      ("1,250.50", "1,875.75"), ("1.000,00 B", "1.500,00 B"), ("₺1.000 TL", "₺1.500 TL")):
        t = sayi.oku_tutar(ham)
        assert t is not None and sayi.yaz_tutar(t, sayi.olcek(t.deger, Decimal("1.5"), Decimal("0.01") if t.hane else Decimal(1))) == yeni, ham


def test_ayni_tohum_ayni_cikti_farkli_tohum_farkli(tmp_path: Path) -> None:
    g = BICIM / "ziraat_benzeri_cp1254_borc_alacak.csv"
    a, _, _ = calistir(g, tmp_path, tohum="x")
    veri_a = a.read_bytes()
    b, _, _ = calistir(g, tmp_path, tohum="x")
    assert veri_a == b.read_bytes()
    c, _, _ = calistir(g, tmp_path, tohum="y")
    assert veri_a != c.read_bytes()


def test_xlsx_ustveri_temizlenir(tmp_path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.comments import Comment

    wb = Workbook()
    ws = wb.active
    ws.title = "Mehmet Kaya Ltd"
    ws.append(["Hesap Sahibi: Mehmet Kaya Ltd"])
    ws.append(["Tarih", "Açıklama", "Tutar", "Bakiye"])
    ws.append(["01.03.2026", "HAVALE Mehmet Kaya", "100,00", "1.100,00"])
    ws["B3"].comment = Comment("not: Mehmet", "Mehmet")
    wb.properties.creator = "Mehmet Kaya"
    wb.properties.title = "Mehmet ekstre"
    g = tmp_path / "g.xlsx"
    wb.save(g)
    cikti, _, _ = calistir(g, tmp_path)
    c = load_workbook(cikti)
    assert "mehmet" not in "\n".join(metinler(cikti)).lower() and "kaya" not in "\n".join(metinler(cikti)).lower()
    assert c.properties.creator == "anonim" and not c.properties.title
    assert c.active["B3"].comment is None


def test_desteklenmeyen_dosyalar_acikca_reddedilir(tmp_path: Path) -> None:
    for ad, veri, parca in (("e.pdf", b"%PDF-1.4 x", "PDF"), ("e.xls", b"\xd0\xcf\x11\xe0abc", ".xls"), ("e.sta", b":20:X", "MT940"), ("e.docx", b"abc", "desteklenmez")):
        g = tmp_path / ad
        g.write_bytes(veri)
        with pytest.raises(cli.Reddedildi, match=parca):
            cli.calistir(g, tmp_path / "o.out")
    g = tmp_path / "e.csv"
    g.write_text("Tarih;Açıklama;Tutar\n", encoding="utf-8")
    assert cli.main([str(g), "-o", str(g)]) == 2                                          # girdinin üstüne yazmaz
    assert cli.main([str(tmp_path / "yok.csv")]) == 2


def test_cikti_varsa_ustune_yazmaz(tmp_path: Path) -> None:
    g, o = tmp_path / "e.csv", tmp_path / "o.csv"
    g.write_text("Tarih;Açıklama;Tutar\n01.03.2026;x;1,00\n", encoding="utf-8")
    o.write_text("eski", encoding="utf-8")
    assert cli.main([str(g), "-o", str(o), "--kontrol-yok"]) == 2
    assert o.read_text(encoding="utf-8") == "eski"


def test_tablo_basligi_bulunamazsa_uyarir(tmp_path: Path) -> None:
    g = tmp_path / "e.csv"
    g.write_text("Merhaba;Dunya\nAhmet Yilmaz;12345678\n", encoding="utf-8")
    cikti, rapor, metin = calistir(g, tmp_path)
    assert any("tablo başlığı tanınmadı" in u for u in rapor.uyarilar) and "UYARI" in metin
    assert "Ahmet" not in cikti.read_text(encoding="utf-8") and "12345678" not in cikti.read_text(encoding="utf-8")


# ── Ürünün kendi okuyucusu: girdi ve çıktıda aynı sonuç ──────────────────────────────────────────────────

_GIRDI_CACHE: dict[Path, dict] = {}


def _girdi_sonucu(p: Path) -> dict:
    if p not in _GIRDI_CACHE:
        _GIRDI_CACHE[p] = kontrol.oku(p)
    return _GIRDI_CACHE[p]


@pytest.mark.parametrize("girdi", OKUYUCU, ids=kimlik)
def test_okuyucu_ayni_sonucu_verir_olcek_1(girdi: Path, tmp_path: Path) -> None:
    cikti, _, _ = calistir(girdi, tmp_path, olcek="1")
    g, c = _girdi_sonucu(girdi), kontrol.oku(cikti)
    for anahtar in ("ok", "satir", "kabul", "bekleyen", "yon", "nedenler", "sayim", "bakiye_kaniti", "acilis_kapanis_tutar",
                    "kapanis", "acilis", "gelir_toplami", "gider_toplami"):
        assert g[anahtar] == c[anahtar], (girdi.name, anahtar, g, c)


@pytest.mark.parametrize("girdi", OKUYUCU, ids=kimlik)
def test_okuyucu_ayni_sonucu_verir_rastgele_olcek_ve_kaydirma(girdi: Path, tmp_path: Path) -> None:
    cikti, _, _ = calistir(girdi, tmp_path, olcek="rastgele", gun=-17)
    g, c = _girdi_sonucu(girdi), kontrol.oku(cikti)
    for anahtar in ("ok", "satir", "kabul", "bekleyen", "yon", "nedenler", "bakiye_kaniti", "acilis_kapanis_tutar"):
        assert g[anahtar] == c[anahtar], (girdi.name, anahtar, g, c)
    for ad, deger in g["sayim"].items():
        assert c["sayim"].get(ad, 0) == deger, (girdi.name, ad)
    assert [d[5:] for d in g["tarihler"]] != [d[5:] for d in c["tarihler"]] or not g["tarihler"]    # tarihler gerçekten kaydı
