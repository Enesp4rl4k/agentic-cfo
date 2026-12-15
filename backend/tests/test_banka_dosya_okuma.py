"""Banka dosyası okuma katmanı: aynı beş hareket, her biçimde aynı satırlar; önizleme ne anladığını gösterir.

Dosyalar KURGUSALDIR (tests/banka_dosya_ornek.py): gerçek bir banka dosyası görülmedi, hiçbir banka adı anılmaz.
Her test `onizleme.onizle`den geçer: yüklemenin gerçek okuyucuları, model kapalı, hiçbir şey yazılmaz.
"""
from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import pytest

from app.api.veri_onizleme import onizle
from app.config import get_settings
from app.services.ingest.ekle import Sahip
from app.services.sheet_child import ayirici, kodlama_tani
from tests import banka_dosya_ornek as O

FIX = Path(__file__).resolve().parent / "fixtures" / "banka_dosya"


@pytest.fixture(autouse=True)
def _ortam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)

    async def taban_yok(_org: Any) -> str | None:
        return None

    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_yok)


async def on(ad: str, veri: bytes) -> dict[str, Any]:
    out = await onizle(None, Sahip(None, "u"), [(ad, veri)])
    return out["dosyalar"][0]


def beklenen(p: dict[str, Any]) -> list[tuple[str, int, str]]:
    return sorted((r["tarih"], r["tutar_kurus"], r["yon"]) for r in p["ornek"])


def csv_tr(**kw: Any) -> bytes:
    return O.csv_bytes(O.satirlar(**kw))


# ── 1. Aynı beş hareket, her biçimde ─────────────────────────────────────────────────────────────

BICIMLER: dict[str, tuple[str, Any]] = {
    "xlsx_borc_alacak": ("e.xlsx", lambda: O.xlsx(O.satirlar("borc_alacak"))),
    "xlsx_isaretli": ("e.xlsx", lambda: O.xlsx(O.satirlar("isaretli"))),
    "xlsx_gosterge_ba": ("e.xlsx", lambda: O.xlsx(O.satirlar("gosterge"))),
    "xlsx_giris_cikis_bakiyesiz": ("e.xlsx", lambda: O.xlsx(O.satirlar("giris_cikis"))),
    "xls_ikili": ("e.xls", lambda: (FIX / "banka_xls_ust_alt.xls").read_bytes()),
    "xls_html_tablo": ("e.xls", lambda: O.html_xls(O.satirlar("borc_alacak"))),
    "csv_noktalivirgul_cp1254": ("e.csv", lambda: O.csv_bytes(O.satirlar("borc_alacak"), "cp1254", ";")),
    "csv_virgul_utf8bom_ingilizce": ("e.csv", lambda: O.csv_bytes(O.ingilizce(), "utf-8-sig", ",")),
    "csv_sekme_utf8": ("e.csv", lambda: O.csv_bytes(O.satirlar("isaretli"), "utf-8", "\t")),
    "csv_boru_iso88599": ("e.csv", lambda: O.csv_bytes(O.satirlar("gosterge"), "iso-8859-9", "|")),
    "txt_sekme_cp1254": ("e.txt", lambda: O.csv_bytes(O.satirlar("borc_alacak"), "cp1254", "\t")),
}


@pytest.mark.parametrize("kimlik", sorted(BICIMLER))
async def test_ayni_hareketler_her_bicimde_ayni_okunur(kimlik: str) -> None:
    ad, uret = BICIMLER[kimlik]
    d = await on(ad, uret())
    assert d["durum"] == "onizleme", d.get("mesaj")
    p = d["onizleme"]
    assert p["sayilar"]["kabul"] == 5 and p["sayilar"]["bekleyen"] == 0 and p["sayilar"]["hesaplanamayan"] == 0
    assert beklenen(p) == O.BEKLENEN
    assert p["para"]["kodlar"] == {"TRY": 5} and p["para"]["durum"] == "belirtilmis"
    assert p["tarih_araligi"] == {"ilk": "2026-02-03", "son": "2026-02-09"}
    assert p["onaylanabilir"] is True and len(p["imza"]) == 64


@pytest.mark.parametrize("kimlik", sorted(BICIMLER))
async def test_acilis_ve_kapanis_bakiyesi_hareketlerle_tutuyor(kimlik: str) -> None:
    ad, uret = BICIMLER[kimlik]
    (m,) = (await on(ad, uret()))["onizleme"]["mutabakat"]
    assert m["durum"] == "tutuyor" and m["fark"] == "0.00" and m["para"] == "TRY"
    assert m["acilis"] == "10000.00" and m["kapanis"] == str(O.KAPANIS)


async def test_ikili_xls_sayi_ve_tarih_hucreleri_gercek_tipinde_okunur() -> None:
    d = await on("e.xls", (FIX / "banka_xls_sayisal.xls").read_bytes())
    p = d["onizleme"]
    assert p["sayilar"]["kabul"] == 5 and beklenen(p) == O.BEKLENEN
    assert p["bicim"]["tur"] == "xls"


# ── 2. Biçim açıkça söylenir: kodlama, ayraç, sayfa, başlık eşleşmesi ──────────────────────────────

@pytest.mark.parametrize(("kimlik", "kodlama", "ayirac"), [
    ("csv_noktalivirgul_cp1254", "cp1254", ";"), ("csv_virgul_utf8bom_ingilizce", "utf-8-sig", ","),
    ("csv_sekme_utf8", "utf-8-sig", "\t"), ("txt_sekme_cp1254", "cp1254", "\t"),
])
async def test_onizleme_kodlamayi_ve_ayraci_soyler(kimlik: str, kodlama: str, ayirac: str) -> None:
    ad, uret = BICIMLER[kimlik]
    b = (await on(ad, uret()))["onizleme"]["bicim"]
    assert b["kodlama"] == kodlama and b["ayirici"] == ayirac


async def test_baslik_eslesmesi_ve_tutulan_sutunlar_gosterilir() -> None:
    veri = O.csv_bytes([*O.satirlar("borc_alacak", alt=False)[:6], ["İşlem Tarihi", "Açıklama", "Borç", "Alacak", "Bakiye", "Dekont No"],
                        ["03.02.2026", "X", "", "10,00", "10.010,00", "D1"]])
    e = (await on("e.csv", veri))["onizleme"]["eslesme"]
    assert {"alan": "tarih", "sutun": "İşlem Tarihi"} in e["eslesen"]
    assert "Dekont No" in e["tutulan"]          # tanınmayan sütun silinmez, adıyla taşınır


async def test_xlsx_sayfa_adi_ve_baslik_satiri_soylenir() -> None:
    b = (await on("e.xlsx", O.xlsx(O.satirlar("borc_alacak"), sayfa="Şubat")))["onizleme"]["bicim"]
    assert b["sayfa"] == "Şubat" and b["baslik_satiri"] == 7 and b["tur"] == "xlsx"


async def test_html_tablosu_olan_xls_tur_olarak_soylenir() -> None:
    assert (await on("e.xls", O.html_xls(O.satirlar())))["onizleme"]["bicim"]["tur"] == "xls_metin"


# ── 3. Kodlama kararı ve ayraç: açık, test edilmiş kural ───────────────────────────────────────────

TR = "ÖDEME İŞLEM ĞÜŞ ığ"


@pytest.mark.parametrize(("veri", "ad"), [
    (TR.encode("utf-8"), "utf-8-sig"), (TR.encode("utf-8-sig"), "utf-8-sig"), (TR.encode("cp1254"), "cp1254"),
    (TR.encode("utf-16"), "utf-16"), (TR.encode("utf-16-le"), "utf-16"),
])
def test_kodlama_karari(veri: bytes, ad: str) -> None:
    metin, kodlama = kodlama_tani(veri)
    assert kodlama == ad and metin.lstrip("﻿") == TR


def test_cp1254in_tanimadigi_bayt_iso_8859_9_ile_okunur() -> None:
    veri = b"A\x81B \xde\xfd"            # 0x81 cp1254'te tanımsızdır; Ş ve ı iki kodlamada da aynıdır
    metin, kodlama = kodlama_tani(veri)
    assert kodlama == "iso-8859-9" and metin.endswith("Şı")


def test_gecerli_utf8_olan_dosya_utf8dir_cp1254_degil() -> None:
    assert kodlama_tani("Müşteri".encode())[1] == "utf-8-sig"
    assert kodlama_tani("Müşteri".encode("cp1254"))[1] == "cp1254"


@pytest.mark.parametrize("d", [";", ",", "\t", "|"])
def test_ayrac_ustteki_aciklama_satirlarina_ragmen_bulunur(d: str) -> None:
    metin = O.metin(O.satirlar("borc_alacak"), d)
    assert ayirici(metin) == d


# ── 4. Tablo bulma: üst bilgi ve alt toplam atlanır, nedeni söylenir ───────────────────────────────

async def test_ust_bilgi_ve_alt_toplam_hareket_sayilmaz_ve_atlanan_nedeniyle_listelenir() -> None:
    p = (await on("e.xlsx", O.xlsx(O.satirlar())))["onizleme"]
    assert p["sayilar"]["kabul"] == 5
    (atlanan,) = [a for a in p["atlanan"] if a["neden"] == "ozet_satiri"]
    assert atlanan["adet"] == 2 and "TOPLAM" in atlanan["ornekler"]


async def test_bozuk_satirin_dosyadaki_satir_numarasi_soylenir() -> None:
    rows = O.satirlar("borc_alacak")
    ilk = next(i for i, r in enumerate(rows) if r[:1] == ["İşlem Tarihi"])
    rows[ilk + 2][2] = "abc"                     # 2. hareketin borcu okunamaz
    rows[ilk + 4][2] = rows[ilk + 4][3] = ""    # 4. hareketin ne borcu ne alacağı var
    for kind, veri in (("xlsx", O.xlsx(rows)), ("csv", O.csv_bytes(rows))):
        p = (await on(f"e.{kind}", veri))["onizleme"]
        sorun = {s["kod"]: s for s in p["bekleyen"]["sorunlar"]}
        assert sorun["amount_unreadable"]["satirlar"] == [ilk + 1 + 2, ilk + 1 + 4], kind    # 1 tabanlı dosya satırı
        assert p["sayilar"]["bekleyen"] == 2 and p["sayilar"]["kabul"] == 3 and p["onaylanabilir"] is True
        assert sorted(r["satir"] for r in p["bekleyen"]["satirlar"]) == [ilk + 1 + 2, ilk + 1 + 4]


# ── 5. Tutar ───────────────────────────────────────────────────────────────────────────────────────

async def test_sonda_eksi_ve_parantez_cikis_okunur() -> None:
    rows = O.satirlar("isaretli")
    ilk = next(i for i, r in enumerate(rows) if r[:1] == ["Tarih"])
    rows[ilk + 2][2] = "7.500,00-"                # sonda eksi
    rows[ilk + 4][2] = "(1.234,56)"               # parantez
    p = (await on("e.csv", O.csv_bytes(rows)))["onizleme"]
    assert p["sayilar"]["bekleyen"] == 0 and beklenen(p) == O.BEKLENEN


async def test_uc_haneli_kuyruk_binlik_sayilir_ama_ondalik_kanitli_sutunda_belirsiz_isaretlenir() -> None:
    def dosya(tutarlar: list[str]) -> bytes:
        rows = [["Hesap Para Birimi: TRY"], ["Tarih", "Açıklama", "Giriş", "Çıkış"]]
        rows += [[f"{i + 3:02d}.02.2026", f"H{i}", t, ""] for i, t in enumerate(tutarlar)]
        return O.csv_bytes(rows)

    # Sütunun TAMAMI "1.250" gibi: hiçbir hücre ondalık göstermiyor, para birimi 2 ondalıklı: binlik.
    p = (await on("e.csv", dosya(["1.250", "2.000", "500"])))["onizleme"]
    assert sorted(r["tutar_kurus"] for r in p["ornek"]) == [50000, 125000, 200000]
    # Aynı sütunda "12.5" (nokta ondalık) var: "1.234" artık üç ondalıktır, sessizce okunmaz.
    p = (await on("e.csv", dosya(["12.5", "1.234", "7.25"])))["onizleme"]
    assert {s["kod"] for s in p["bekleyen"]["sorunlar"]} >= {"amount_uncertain"} and p["sayilar"]["bekleyen"] >= 1


async def test_ingilizce_sayi_bicimi_okunur() -> None:
    p = (await on("e.csv", O.csv_bytes(O.ingilizce(), "utf-8", ",")))["onizleme"]
    assert beklenen(p) == O.BEKLENEN


# ── 6. Tarih ───────────────────────────────────────────────────────────────────────────────────────

def _tarihli(tarihler: list[str]) -> bytes:
    rows = [["Hesap Para Birimi: TRY"], ["Tarih", "Açıklama", "Giriş", "Çıkış"]]
    rows += [[t, f"H{i}", "100,00", ""] for i, t in enumerate(tarihler)]
    return O.csv_bytes(rows)


@pytest.mark.parametrize("tarihler", [
    ["03.02.2026", "04.02.2026", "05.02.2026"], ["2026-02-03", "2026-02-04", "2026-02-05"],
    ["03/02/2026", "04/02/2026", "13/02/2026"],          # 13/02: gün-ay sırası KANITLI
])
async def test_tarih_bicimleri_sutun_kanitiyla_gun_once_okunur(tarihler: list[str]) -> None:
    p = (await on("e.csv", _tarihli(tarihler)))["onizleme"]
    assert p["sayilar"]["bekleyen"] == 0 and p["sayilar"]["kabul"] == 3
    assert p["tarih_araligi"]["ilk"].startswith("2026-02-0") or p["tarih_araligi"]["son"] == "2026-02-13"


async def test_gun_ay_ya_da_ay_gun_olabilen_sutun_kullaniciya_belirsiz_diye_gosterilir() -> None:
    p = (await on("e.csv", _tarihli(["02/03/2026", "04/05/2026", "06/07/2026"])))["onizleme"]
    assert p["sayilar"]["kabul"] == 0 and p["sayilar"]["bekleyen"] == 3
    assert {s["kod"] for s in p["bekleyen"]["sorunlar"]} >= {"date_ambiguous"}
    assert "tarih_sirasi_belirsiz" in {u["kod"] for u in p["uyarilar"]}


async def test_excel_seri_numarali_tarih_hucresi_okunur() -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["Hesap Para Birimi: TRY"])
    ws.append(["Tarih", "Açıklama", "Giriş", "Çıkış"])
    for i, serial in enumerate([46056, 46057, 46058]):          # 2026-02-03 .. 2026-02-05, hücre biçimi "Genel"
        ws.append([serial, f"H{i}", 100.0, None])
    import io

    buf = io.BytesIO()
    wb.save(buf)
    p = (await on("e.xlsx", buf.getvalue()))["onizleme"]
    assert p["sayilar"]["kabul"] == 3 and p["tarih_araligi"] == {"ilk": "2026-02-03", "son": "2026-02-05"}


# ── 7. Para birimi: yazılmadıysa bilinmez, taban onaylı değilse satır bekler ─────────────────────────

async def test_para_birimi_yoksa_satirlar_bekler_ve_kullanicidan_istenir() -> None:
    p = (await on("e.csv", csv_tr(para=None)))["onizleme"]
    assert p["sayilar"]["kabul"] == 0 and p["sayilar"]["bekleyen"] == 5
    assert p["para"]["durum"] == "belirtilmemis" and p["para"]["belirtilmemis_satir"] == 5 and p["para"]["taban_onayli"] is None
    assert "currency_unknown" in {s["kod"] for s in p["bekleyen"]["sorunlar"]}
    assert "para_birimi_belirtilmemis" in {u["kod"] for u in p["uyarilar"]}


async def test_onayli_taban_para_birimi_varsa_kullanilir_ama_varsayim_diye_isaretlenir(monkeypatch: pytest.MonkeyPatch) -> None:
    async def taban(_org: Any) -> str:
        return "TRY"

    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban)
    p = (await on("e.csv", csv_tr(para=None)))["onizleme"]
    assert p["sayilar"]["kabul"] == 5
    assert p["para"]["varsayilan_uygulanan"] == 5 and p["para"]["durum"] == "belirtilmemis"


async def test_para_birimi_sutunu_satirin_kendi_para_birimini_belirler() -> None:
    rows = [["Tarih", "Açıklama", "Giriş", "Çıkış", "Para Birimi"], ["03.02.2026", "A", "100,00", "", "TRY"],
            ["04.02.2026", "B", "200,00", "", "USD"], ["05.02.2026", "C", "", "50,00", "EUR"]]
    p = (await on("e.csv", O.csv_bytes(rows)))["onizleme"]
    assert p["para"]["kodlar"] == {"TRY": 1, "USD": 1, "EUR": 1}
    assert p["para"]["durum"] == "karisik"


async def test_para_birimleri_hicbir_zaman_toplanmaz_mutabakat_birimi_bilinmiyorsa_hesaplanmaz() -> None:
    rows = [["Açılış Bakiyesi: 1.000,00"], ["Tarih", "Açıklama", "Giriş", "Çıkış", "Para Birimi"],
            ["03.02.2026", "A", "100,00", "", "TRY"], ["04.02.2026", "B", "200,00", "", "USD"], ["Kapanış Bakiyesi: 1.300,00"]]
    (m,) = (await on("e.csv", O.csv_bytes(rows)))["onizleme"]["mutabakat"]
    assert m["durum"] == "hesaplanamadi" and "para_birimi" in m["neden"]


# ── 8. Mutabakat: tutmuyorsa fark gösterilir, düzeltilmez ─────────────────────────────────────────

async def test_mutabakat_tutmuyorsa_fark_gosterilir_satirlar_oldugu_gibi_kalir() -> None:
    p = (await on("e.csv", csv_tr(kapanis=O.KAPANIS + O.Decimal("4.06"))))["onizleme"]
    (m,) = p["mutabakat"]
    assert m["durum"] == "tutmuyor" and m["fark"] == "4.06"
    assert m["hareket_toplami"] == str(O.KAPANIS - O.ACILIS)
    assert p["sayilar"]["kabul"] == 5 and "mutabakat_tutmuyor" in {u["kod"] for u in p["uyarilar"]}


async def test_yonu_belirsiz_satir_varsa_mutabakat_tutuyor_denmez() -> None:
    rows = O.satirlar("giris_cikis")
    ilk = next(i for i, r in enumerate(rows) if r[:1] == ["Tarih"])
    rows[ilk + 2][2] = rows[ilk + 2][3] = ""     # ne giriş ne çıkış
    (m,) = (await on("e.csv", O.csv_bytes(rows)))["onizleme"]["mutabakat"]
    assert m["durum"] == "hesaplanamadi"


async def test_beyan_yoksa_mutabakat_alani_bos() -> None:
    assert (await on("e.csv", csv_tr(ust=False, alt=False)))["onizleme"]["mutabakat"] == []


# ── 9. Önizleme hiçbir şey yazmaz ──────────────────────────────────────────────────────────────────

async def test_onizleme_geride_dosya_birakmaz(tmp_path: Path) -> None:
    await on("e.xlsx", O.xlsx(O.satirlar()))
    depo = tmp_path / "depo"
    assert not [p for p in depo.rglob("*") if p.is_file()]


async def test_ayni_dosya_iki_kez_gonderilirse_bir_kez_gosterilir() -> None:
    veri = csv_tr()
    out = await onizle(None, Sahip(None, "u"), [("a.csv", veri), ("b.csv", veri)])
    assert [d["durum"] for d in out["dosyalar"]] == ["onizleme", "mukerrer"]


async def test_ekstre_olmayan_dosya_dogrudan_diye_isaretlenir() -> None:
    rows = [["Ad Soyad", "Unvan", "Brüt Maaş", "Departman"], ["Ali Veli", "Uzman", "50.000,00", "Satış"]]
    d = await on("personel.csv", O.csv_bytes(rows))
    assert d["durum"] in ("dogrudan", "taninmadi") and "onizleme" not in d


# ── 10. Hata iletileri: yapılabilir iş söyler, teknik iz yok ─────────────────────────────────────────

async def test_tarih_sutunu_olmayan_dosya_neyi_aradigimizi_soyler() -> None:
    d = await on("e.csv", O.csv_bytes([["Açıklama", "Tutar"], ["X", "10,00"], ["Y", "20,00"]]))
    assert d["durum"] in ("reddedildi", "taninmadi")
    assert "tarih" in d["mesaj"].lower() and "Traceback" not in d["mesaj"]


@pytest.mark.parametrize("ad", ["e.xlsx", "e.xls", "e.csv", "e.txt", "e.sta"])
async def test_cop_dosya_aciklayici_hata_verir(ad: str) -> None:
    d = await on(ad, b"\x00\x01\x02garbage\xff\xfe" * 20)
    assert d["durum"] in ("reddedildi", "taninmadi")
    assert d["mesaj"] and "Traceback" not in d["mesaj"] and "invalid file" not in d["mesaj"].lower()


async def test_bos_dosya_hata_verir() -> None:
    assert (await on("e.csv", b""))["durum"] in ("reddedildi", "taninmadi")


async def test_gorunur_hata_iletisi_turkce() -> None:
    d = await on("e.xlsx", b"PK\x03\x04 not a zip")
    assert d["durum"] in ("reddedildi", "taninmadi") and "Excel" in d["mesaj"]


# ── 11. Güvenlik ───────────────────────────────────────────────────────────────────────────────────

async def test_formul_gibi_baslayan_hucre_veridir_hesaplanmaz() -> None:
    rows = O.satirlar("borc_alacak")
    ilk = next(i for i, r in enumerate(rows) if r[:1] == ["İşlem Tarihi"])
    rows[ilk + 1][1] = "=HYPERLINK(\"http://x\";\"a\")"
    rows[ilk + 2][1] = "@SUM(1+1)"
    rows[ilk + 3][1] = "+cmd|' /C calc'!A0"
    p = (await on("e.csv", O.csv_bytes(rows)))["onizleme"]
    assert p["sayilar"]["kabul"] == 5
    assert [r["aciklama"] for r in p["ornek"][:3]] == [rows[ilk + 1][1], rows[ilk + 2][1], rows[ilk + 3][1]]


def test_disa_aktarimda_formul_gibi_baslayan_metin_kacirilir() -> None:
    from app.services.privacy.csv_export import _text

    for v in ("=1+1", "+1", "-1", "@a", "\tx"):
        assert _text(v).startswith("'")


async def test_boyut_sinirini_asan_dosya_reddedilir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_upload_size_mb", 0, raising=False)
    d = await on("e.csv", csv_tr())
    assert d["durum"] == "reddedildi" and "MB" in d["mesaj"]


async def test_satir_siniri_asilirsa_dosya_kirpilmaz_reddedilir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "sheet_max_rows", 8, raising=False)
    d = await on("e.xlsx", O.xlsx(O.satirlar()))
    assert d["durum"] in ("reddedildi", "taninmadi") and ("satır" in d["mesaj"] or "SHEET_MAX_ROWS" in d["mesaj"])


async def test_makrolu_calisma_kitabi_uzantisi_kabul_edilmez() -> None:
    d = await on("e.xlsm", O.xlsx(O.satirlar()))
    assert d["durum"] == "reddedildi"


# ── 12. Hiçbir bayt dizisi okumayı çökertmez ───────────────────────────────────────────────────────

def test_kodlama_ve_mt940_ayristirici_rastgele_baytlarda_hic_hata_vermez() -> None:
    from app.parsers.mt940 import ayristir
    from app.services.ingest.mt940_tablo import mt940_oku

    rnd = random.Random(940)
    parcalar = [b":20:", b":25:", b":60F:", b":61:", b":86:", b":62F:", b"\n", b"\r\n", b"C260201TRY1000,00", b"2602010201C250,00NTRF",
                b"?20", b"{4:", b"-}", b"\xff", b"\x00", "ÖĞİ".encode("cp1254")]
    for _ in range(3000):
        veri = b"".join(rnd.choice(parcalar) if rnd.random() < 0.7 else bytes(rnd.randrange(256) for _ in range(rnd.randrange(8)))
                        for _ in range(rnd.randrange(1, 40)))
        kodlama_tani(veri)
        mt940_oku(veri)
        ayristir(veri.decode("latin-1"))


async def test_rastgele_baytlar_yapilandirilmis_cevap_verir() -> None:
    rnd = random.Random(7)
    for ad in ("a.csv", "a.txt", "a.sta", "a.mt940", "a.csv"):
        veri = bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 600)))
        d = await on(ad, veri)
        assert d["durum"] in ("onizleme", "reddedildi", "taninmadi", "dogrudan", "secim_gerekli")
        assert "Traceback" not in str(d.get("mesaj", ""))


# ── Sertleştirme: eksik veri eksik gösterilir, düşmanca satır hızlı biter ──────────────────────────

def test_okunamayan_bakiye_tutari_hesaplanamadi_der_sifir_saymaz() -> None:
    from app.services.ingest.mutabakat import ACILIS, KAPANIS, Beyan, kontrol

    satirlar = [{"amount_cents": 100, "type": "income", "currency": "TRY"}]
    for acilis_kurus, kapanis_kurus in ((None, 100_00), (100_00, None), (None, None)):
        m = kontrol([Beyan(ACILIS, acilis_kurus, None, "Açılış"), Beyan(KAPANIS, kapanis_kurus, None, "Kapanış")], satirlar)
        assert m is not None and m["durum"] == "hesaplanamadi" and m["neden"] == "bakiye_tutari_okunamadi"
        assert "fark" not in m and "kapanis" not in m


_DUSMAN = {
    "rakamlar": "1" * 50_000, "rakam_bosluk": "1 " * 25_000, "rakam_nokta": "1." * 25_000, "rakam_virgul_x": ("1 ," * 20_000) + "x",
    "etiketli": "Açılış Bakiyesi: " + "1 " * 25_000 + "x", "parantez": "(" * 50_000 + "1", "eksiler": "-" * 50_000,
    "iki_nokta": ": " * 25_000 + "1", "toplam_sonek": "1 1 " * 12_500 + "toplam",
}


@pytest.mark.parametrize("ad", sorted(_DUSMAN))
def test_dusmanca_uzun_satir_dogrusal_surede_biter(ad: str) -> None:
    satir = _DUSMAN[ad]
    import time

    from app.services.ingest.mutabakat import _beyan
    from app.services.ingest.table import is_summary_line

    t0 = time.perf_counter()
    _beyan(satir, ",")
    is_summary_line(satir)
    assert time.perf_counter() - t0 < 2.0


def test_swift_blok_sokucu_dusmanca_metinde_hizli_ve_hatasiz() -> None:
    import time

    from app.parsers.mt940 import ayristir

    t0 = time.perf_counter()
    for metin in ("{1:" * 20_000, "{1:{x}" * 10_000, "{" * 50_000, "{1:" + "{x}" * 20_000, "{4:\n" + ":61:" * 10_000):
        ayristir(metin)
    assert time.perf_counter() - t0 < 5.0


def test_tek_hucreli_bakiye_satirlari_eskisi_gibi_okunur() -> None:
    from app.services.ingest.mutabakat import ACILIS, KAPANIS, _beyan

    b = _beyan("Açılış Bakiyesi: 1.000,00 TL", ",")
    assert (b.tur, b.kurus, b.para) == (ACILIS, 100_000, "TRY")
    assert _beyan("Kapanış Bakiyesi = (2.500,50)", ",").kurus == -250_050
    assert _beyan("Kapanış Bakiyesi -2.500,50", ",").kurus == -250_050
    assert _beyan("Kapanış Bakiyesi", ",") is None and _beyan("Toplam: 5,00", ",") is None
    assert _beyan("Closing Balance: 10,00", ",").tur == KAPANIS
