"""Blok başlığı para birimini TÜRKÇE SÖZCÜKLE söylüyorsa ("Dolar Hesabı", "Türk Lirası Hesabı") dosya hesap hesap bölünür; metin yoluyla
(sütunsuz) okunan çok hesaplı PDF de başlıklar varsa aynı hesap-başına bakiye zincirini kullanır.

Sınama ölçüsü gerçektir (`tests/fixtures/ekstre_sekil_sinamasi/uret.py` her dosyanın doğru toplamını hareket listesinden hesaplar):
  * sözcükle adlandırılan bloklar CSV, XLSX ve konumlu PDF'te aynı sonucu verir: her hareket doğru yön ve para birimiyle, toplamlar para birimi
    başına gerçeğe eşit, hiçbir satır beklemez;
  * başlıklı metin PDF'i bölünür ve her hesap kendi zincirinde okunur; BAŞLIKSIZ metin PDF'i eskisi gibi okunur (bölünmemiş okumayla birebir aynı);
  * bir hareketin AÇIKLAMASINDA geçen "Dolar" / "Euro Hesabı'na virman" bir hesap başlatmaz;
  * bir hesabın zinciri bozuksa dosya TEK soruyla bekler: dengeli hesap tek başına kabul edilmez (tek soru kuralı değişmedi).
"""
from __future__ import annotations

import importlib.util
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from app.services.ingest.dosya_toplami import dosya_toplamlari
from app.services.ingest.hesap_gruplari import bolumler, metin_basligi
from app.services.ingest.metin_gruplari import metin_bolumleri
from tests.ekstre_yol import dogrudan, imza

URET = Path(__file__).resolve().parent / "fixtures" / "ekstre_sekil_sinamasi" / "uret.py"
HESAP_ADI = ["30_hesap_adi_lira_dolar_euro", "30b_hesap_adi_tl_vadesiz_dolar_sterlin", "30c_hesap_adi_tl_abd_dolari_avro"]
METIN = ["31_pdf_satir_iki_hesap_basliklari", "31b_pdf_satir_uc_hesap_basliklari"]


def _uret():
    spec = importlib.util.spec_from_file_location("ekstre_sekil_uret_hesap_adi", URET)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def korpus(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    hedef = tmp_path_factory.mktemp("hesap_adi")
    return hedef, _uret().uret(hedef, hesap_adi=True)


def _anahtar(r: dict[str, Any]) -> tuple[str, int, str, str]:
    return (str(r["transaction_date"])[:10], abs(int(r["amount_cents"])), str(r["type"]), str(r["currency"]))


def _gercek(t: dict[str, Any]) -> Counter[tuple[str, int, str, str]]:
    return Counter((d, a, y, p) for d, a, y, p in t["satirlar"])


def _toplamlar_gercege_esit(ad: str, t: dict[str, Any], kabul: list[dict[str, Any]]) -> None:
    toplamlar = {r["para"]: r for r in dosya_toplamlari(kabul)}
    assert set(toplamlar) == set(t["para"]), f"{ad}: para birimleri {set(toplamlar)}"      # para birimleri ASLA birleşmez
    for para, gercek in t["para"].items():
        assert (toplamlar[para]["giris_kurus"], toplamlar[para]["cikis_kurus"]) == (gercek["giris"], gercek["cikis"]), f"{ad} {para}"
        assert toplamlar[para]["hareket"] == gercek["satir"]


# ── başlık tanıma: yalnız başlık satırında, yalnız sözlüğün tamamı ─────────────────────────────

@pytest.mark.parametrize(("satir", "beklenen"), [
    ("Dolar Hesabı", "USD"), ("DOLAR HESABI", "USD"), ("dolar hesabi", "USD"), ("Vadesiz Dolar Hesabı", "USD"), ("ABD Doları", "USD"),
    ("ABD DOLARI", "USD"), ("Euro Hesabı", "EUR"), ("EURO HESABI", "EUR"), ("Avro Hesabı", "EUR"), ("Sterlin Hesabı", "GBP"),
    ("İngiliz Sterlini Hesabı", None), ("TL Hesabı", "TRY"), ("Türk Lirası Hesabı", "TRY"), ("TÜRK LİRASI HESABI", "TRY"),
    ("türk lirası hesabı", "TRY"), ("Vadesiz TL Hesabı", "TRY"), ("Para Birimi: USD", "USD"),
])
def test_para_birimini_sozcukle_soyleyen_baslik_taninir(satir: str, beklenen: str | None) -> None:
    sonuc = metin_basligi(satir)
    if beklenen is None:
        assert sonuc is None            # sözlükte olmayan söz: tanınmaz, bir şey tahmin edilmez
    else:
        assert sonuc == (beklenen, "")


@pytest.mark.parametrize("satir", [
    "Dolar alımı", "Euro Hesabı'na virman", "Dolar Hesabı'ndan EFT", "Dolar", "Euro", "Hesap", "Kira ödemesi", "Euro bozdurma",
    "Dolar alımı Euro Hesabı", "Sterlin alımı", "Avro bozdurma", "Hesap Hareketleri Ekstresi",
])
def test_aciklama_ya_da_tek_sozcuk_baslik_sayilmaz(satir: str) -> None:
    assert metin_basligi(satir) is None


def test_iki_para_birimi_anan_baslik_ayirt_edilemez() -> None:
    assert metin_basligi("Dolar ve Euro Hesabı") is False


def _tablo_satiri(**kw: str) -> dict[str, str]:
    return {"tarih": "01.03.2026", "aciklama": "x", "borc": "1,00", "alacak": "", "bakiye": "9,00", **kw}


def test_islem_aciklamasindaki_para_sozcuku_tablo_satirini_bolmez() -> None:
    rows = [_tablo_satiri(aciklama="Dolar alımı"), _tablo_satiri(aciklama="Euro Hesabı'na virman"), _tablo_satiri(aciklama="Avro bozdurma")]
    assert bolumler(rows) is None
    baslik = {"tarih": "Dolar Hesabı", "aciklama": "", "borc": "", "alacak": "", "bakiye": ""}
    assert bolumler([_tablo_satiri(), baslik, _tablo_satiri(), _tablo_satiri()]) is None      # tek hesap: bölünecek bir şey yok
    ikinci = {**baslik, "tarih": "Euro Hesabı"}
    assert bolumler([baslik, _tablo_satiri(), ikinci, _tablo_satiri()]) == [[0, 1], [2, 3]]


# ── (a) XLSX / CSV ve (b) konumlu PDF: bloklar sözcükle adlandırılmış ─────────────────────────────

@pytest.mark.parametrize("ad", HESAP_ADI)
@pytest.mark.parametrize("uzanti", ["csv", "xlsx", "pdf"])
async def test_sozcukle_adlandirilan_bloklar_bolunur_her_zincir_dogrulanir_toplamlar_tam(ad: str, uzanti: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    dosya = {"csv": f"{ad}.csv", "xlsx": f"{ad}_xlsx.xlsx", "pdf": f"{ad}_pdf.pdf"}[uzanti]
    t = truth[dosya]
    patch, kabul, bekleyen = await dogrudan(hedef / dosya, "TRY", tmp_path, monkeypatch)
    assert bekleyen == [], f"{dosya}: bekleyen satırlar: {[r.get('hold_reasons') for r in bekleyen]}"
    assert _gercek(t) == Counter(_anahtar(r) for r in kabul)                  # her hareket, doğru yön ve para birimiyle, bir kez
    _toplamlar_gercege_esit(dosya, t, kabul)
    assert len({r["currency"] for r in kabul}) == 3 and "TRY" in {r["currency"] for r in kabul}
    if uzanti == "pdf":
        assert patch["ingest_counts"]["pdf_yolu"] == "sutun"
    assert patch["ingest_counts"]["summary_skipped"] == 3                     # üç başlık satırı: hareket değil, sayılmış ve söylenmiş


@pytest.mark.parametrize("ad", HESAP_ADI)
async def test_csv_xlsx_ve_pdf_ayni_sonucu_verir(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, _t = korpus
    sonuc = {}
    for uzanti, adi in (("csv", ad), ("xlsx", f"{ad}_xlsx"), ("pdf", f"{ad}_pdf")):
        klasor = tmp_path / uzanti
        klasor.mkdir()
        _, kabul, bekleyen = await dogrudan(hedef / f"{adi}.{uzanti}", "TRY", klasor, monkeypatch)
        sonuc[uzanti] = imza(kabul, bekleyen)
    assert sonuc["xlsx"] == sonuc["csv"] and sonuc["pdf"] == sonuc["csv"]


# ── (c) metin yolu: başlıklı çok hesaplı PDF bölünür ve doğrulanır ────────────────────────────────

@pytest.mark.parametrize("ad", METIN)
async def test_basliklari_olan_metin_pdfi_hesap_hesap_okunur(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    t = truth[f"{ad}.pdf"]
    patch, kabul, bekleyen = await dogrudan(hedef / f"{ad}.pdf", "TRY", tmp_path, monkeypatch)
    c = patch["ingest_counts"]
    assert c["pdf_yolu"] == "metin"                                           # sütun yapısı yok: metin satırları okundu
    assert bekleyen == [], [r.get("hold_reasons") for r in bekleyen]
    assert _gercek(t) == Counter(_anahtar(r) for r in kabul)
    _toplamlar_gercege_esit(ad, t, kabul)
    assert all(r.get("direction_from_balance") for r in kabul)                # her yön KENDİ hesabının bakiye zincirinden okundu
    # başlık satırları hareket değil: satır sayımı tutar (okunan = çıkan + atlanan), başlıklar atlananlar arasında söylenir
    # (para sözcüğü içeren başlık satırı "okunamayan satır" olurdu: listelenir; "Türk Lirası Hesabı" gibi hiç para sözcüğü içermeyen zaten satır dışıdır)
    basliklar = sum(1 for s in c["summary_lines"] if "hesap başlığı" in s.get("reason", ""))
    assert basliklar >= len(t["para"]) - 1 and c["non_row_lines"] >= len(t["para"]) - basliklar
    assert c["read"] == c["emitted"] + c["summary_skipped"] + c["non_row_lines"] + c["continuation"]
    assert c["outside_chain"] == 0


async def test_metin_pdfinde_hesaplar_ayri_zincirde_okunmasa_dolar_devri_beklerdi(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Karşılaştırma: aynı iki hesap BAŞLIKSIZ yazılınca tek zincir olur; ikinci hesabın Devir Bakiye satırı o hesabın açılış bakiyesidir."""
    hedef, truth = korpus
    patch, _kabul, bekleyen = await dogrudan(hedef / "32_pdf_satir_iki_hesap_basliksiz.pdf", "TRY", tmp_path, monkeypatch)
    # Eskiden ikinci hesabın Devir satırı tek başına beklerdi ve dolar satırları TL varsayılarak kabul edilirdi (hata);
    # şimdi dosya iki hesap gösterdiği için TL/USD ayırt edilemeyen 12 hareketin hepsi para birimi sorusuyla bekler. İkinci hesabın Devir
    # satırı (kendi bakiyesine eşit, öncesinin devamı değil) ilk hesabınki gibi satırlardan ayrılır, açıklamasıyla atlananlarda sayılır
    # (blok_acilislari): bekleyen bir satır olarak kalırsa o hesabın para birimi toplu seçilemezdi.
    assert len(bekleyen) == 12 and {r["description"] for r in bekleyen if "direction_unknown" in r["hold_reasons"]} == set()
    assert truth["32_pdf_satir_iki_hesap_basliksiz.pdf"]["beklenen"] == "bekler"


# ── (d) başlıksız metin PDF'i: eskisi gibi ────────────────────────────────────────────────────

async def test_basliksiz_metin_pdfi_gruplama_kapaliyken_okunanla_birebir_ayni(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, _t = korpus
    ad = "32_pdf_satir_iki_hesap_basliksiz.pdf"
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    patch, kabul, bekleyen = await dogrudan(hedef / ad, "TRY", tmp_path / "a", monkeypatch)
    # gruplamanın ÖNCEKİ hali: hiçbir satır bir başlığın altında değil
    import app.services.ingest.door as door

    asil = door.metin_bloklari
    monkeypatch.setattr(door, "metin_bloklari", lambda text, account: ([None] * len(account.transactions), set()))
    eski_patch, eski_kabul, eski_bekleyen = await dogrudan(hedef / ad, "TRY", tmp_path / "b", monkeypatch)
    monkeypatch.setattr(door, "metin_bloklari", asil)
    assert imza(kabul, bekleyen) == imza(eski_kabul, eski_bekleyen)
    assert {r.get("direction_file", {}).get("reason") for r in bekleyen} == {r.get("direction_file", {}).get("reason") for r in eski_bekleyen}
    assert patch["ingest_counts"] == eski_patch["ingest_counts"]
    assert patch["ingest_counts"]["pdf_yolu"] == "metin" and patch["ingest_counts"]["balance_check"] == "unverified"
    # Tek zincirde ikinci hesabın Devir satırı açılış bakiyesi olarak ayrılır. Eskiden kabul edilen 12 satır (dolarlar dahil) tabana (TRY) varsayılır ve
    # "varsayılan" işaretlenirdi: HATA (dolar lira olarak deftere girerdi). Dosya ikinci bir hesap gösterdiği için artık hiçbiri kabul
    # edilmez, 12 satır da para birimi sorusuyla bekler (metin_cok_hesap.py). Başlıklı halinde (31) bu satırlar USD olarak okunur.
    assert kabul == [] and len(bekleyen) == 12 and all(r["currency"] is None and "sheet_conflict" in r["hold_reasons"] for r in bekleyen)


# ── (e) açıklamadaki para sözcüğü bir hesap başlatmaz ──────────────────────────────────────────

@pytest.mark.parametrize("dosya", ["35_hesap_adi_aciklamada_dolar_euro_tek_hesap.csv", "35_hesap_adi_aciklamada_dolar_euro_tek_hesap_xlsx.xlsx"])
async def test_aciklamada_dolar_euro_gecen_tek_hesapli_tablo_bolunmez(dosya: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    t = truth[dosya]
    _, kabul, bekleyen = await dogrudan(hedef / dosya, "TRY", tmp_path, monkeypatch)
    assert _gercek(t) == Counter(_anahtar(r) for r in kabul)                  # beş hareketin hepsi, TRY olarak, doğru yönle
    assert {r["currency"] for r in [*kabul, *bekleyen]} <= {"TRY", None}      # hiçbir satır USD/EUR'a geçmedi
    toplamlar = {r["para"]: r for r in dosya_toplamlari(kabul)}
    assert set(toplamlar) == {"TRY"}
    assert (toplamlar["TRY"]["giris_kurus"], toplamlar["TRY"]["cikis_kurus"]) == (t["para"]["TRY"]["giris"], t["para"]["TRY"]["cikis"])


async def test_aciklama_devami_olan_dolar_euro_satiri_metin_pdfinde_hesap_baslatmaz(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, _t = korpus
    patch, kabul, bekleyen = await dogrudan(hedef / "36_pdf_satir_aciklama_devami_dolar_euro_tek_hesap.pdf", "TRY", tmp_path, monkeypatch)
    assert patch["ingest_counts"]["pdf_yolu"] == "metin"
    assert {r.get("currency") for r in [*kabul, *bekleyen]} <= {"TRY", None}   # EUR/USD yok: o satırlar başlık olarak okunmadı
    assert not any(r.get("currency") in ("USD", "EUR") for r in [*kabul, *bekleyen])
    # o satırlar atlanmadı, sessizce de kabul edilmedi: bugünkü gibi okunamayan satır olarak bekler (tutarı yok, kaybolmadı)
    assert {"Euro Hesabi'na virman", "Dolar alimi"} <= {r["description"] for r in bekleyen}
    assert not any("hesap başlığı" in s.get("reason", "") for s in patch["ingest_counts"]["summary_lines"])


def test_bir_satir_hicbir_basligin_altinda_degilse_ya_da_kendi_para_birimi_celisiyorsa_metin_bolunmez() -> None:
    satir = {"amount_cents": 1, "currency": None}
    assert metin_bolumleri([satir, satir], [("TRY", ""), ("USD", "")]) == [[0], [1]]
    assert metin_bolumleri([satir, satir], [("TRY", ""), None]) is None                 # bir satır hiçbir başlığın altında değil
    assert metin_bolumleri([satir, satir], [("TRY", ""), ("TRY", "")]) is None          # tek hesap
    assert metin_bolumleri([satir, {**satir, "currency": "EUR"}], [("TRY", ""), ("USD", "")]) is None   # satırın kendi para birimi çelişiyor
    assert metin_bolumleri([], []) is None


def test_gruplu_zincir_yalniz_her_hesap_kendi_basina_cozulunce_satirlara_dokunur() -> None:
    from app.services.ingest.metin_gruplari import gruplu_yon as _gruplu_yon

    def satirlar(bakiyeler: list[int], acilis: int) -> list[dict[str, Any]]:
        out, onceki = [], acilis
        for b in bakiyeler:
            out.append({"amount_cents": abs(b - onceki), "type": "income" if b > onceki else "expense", "balance_cents": b, "transaction_date": "2026-03-01"})
            onceki = b
        return out

    tl, usd = satirlar([110, 100, 130, 120], 100), satirlar([1_010, 1_100, 1_050, 1_150], 1_000)
    rows = [*tl, *usd]
    # tek zincir olsaydı TL'den USD'ye geçiş adımı tutmazdı; her hesap kendi zincirinde dosyayı tam doğrular
    assert _gruplu_yon(rows, [[0, 1, 2, 3], [4, 5, 6, 7]], "s", False, "") == ("confirmed", None)
    ters = [*satirlar([110, 100, 130, 120], 100), *({**r, "type": "expense" if r["type"] == "income" else "income"} for r in usd)]
    onceki = [dict(r) for r in ters]
    assert _gruplu_yon(ters, [[0, 1, 2, 3], [4, 5, 6, 7]], "s", False, "") is None      # bir hesabın yönü bakiyesiyle çelişiyor: tek zincire dön
    assert ters == onceki                                                               # hiçbir satıra dokunulmadı


# ── (f) bir hesabın zinciri bozuk, öteki dengeli ───────────────────────────────────────────────

@pytest.mark.parametrize(("dosya", "neden"), [
    ("33_hesap_adi_ikinci_hesabin_zinciri_bozuk.csv", "balance_inconclusive"),
    ("33_hesap_adi_ikinci_hesabin_zinciri_bozuk_xlsx.xlsx", "balance_inconclusive"),
    ("34_pdf_satir_ikinci_hesabin_zinciri_bozuk.pdf", "no_signal"),
])
async def test_bir_hesabin_zinciri_bozuksa_dosya_tek_soruyla_bekler_dengeli_hesap_tek_basina_kabul_edilmez(
    dosya: str, neden: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dengeli TL hesabı ile bozuk USD hesabı: bozuk hesap kendi zincirinde çözülemez, dosya bütün olarak tek zincire döner ve TEK soruyla
    bekler. Hiçbir satır kabul edilmez (TL'nin dengeli olması USD'nin sessizce kabul edilmesine yol açmaz), hiçbiri kaybolmaz."""
    hedef, truth = korpus
    t = truth[dosya]
    patch, kabul, bekleyen = await dogrudan(hedef / dosya, "TRY", tmp_path, monkeypatch)
    assert kabul == []
    assert len(bekleyen) == t["satir"] == 12                                  # her hareket bekleyende
    assert len([r for r in bekleyen if r.get("direction_question")]) == 1     # dosya için tek soru
    assert {(r.get("direction_file") or {}).get("reason") for r in bekleyen} == {neden}
    assert all(r["hold_reasons"] == ["direction_file_unknown"] for r in bekleyen)
    assert patch["ingest_counts"]["balance_check"] in (None, "unverified")
