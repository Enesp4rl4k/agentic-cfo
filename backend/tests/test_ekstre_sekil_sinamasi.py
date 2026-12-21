"""Ekstre ŞEKİL sınaması: yaygın Türk banka dışa aktarım şekillerinin sentetik örnekleri, DOĞRU toplamlarla karşılaştırılır.

Dosyalar `tests/fixtures/ekstre_sekil_sinamasi/uret.py` ile üretilir (gerçek veri yok; adlar ve IBAN'lar uydurma) ve o betik
her dosyanın gerçeğini (satır sayısı, para birimi başına giriş/çıkış, her hareketin tarihi/tutarı/yönü) dosyayı yazmadan önce
hareket listesinden hesaplar. Burada okuyucunun çıktısı o gerçekle karşılaştırılır.

Üç sonuç vardır, dördüncüsü yoktur:
  okunur  her hareket doğru yönle kabul edildi; toplamlar gerçeğe eşit; tutarı boş satırlar "eksik" olarak bekliyor
  kismen  kabul edilenlerin hepsi doğru; kalanı sebebiyle birlikte bekliyor (hiçbiri kaybolmadı)
  bekler  dosya yönü kendinden belirleyemedi: HİÇBİR satır kabul edilmedi, kullanıcıya TEK soru sorulur, cevapsız öneri rakam değiştirmez
  YANLIŞ  kabul edilmiş bir satır gerçekle çelişiyor (yanlış yön/tutar/tarih): bu testlerin hiçbiri buna izin vermez
"""
from __future__ import annotations

import importlib.util
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from app.services.ingest.dosya_toplami import dosya_toplamlari
from app.services.upload_service import FileValidationError, validate_extension
from tests.ekstre_yol import dogrudan, yukleme

URET = Path(__file__).resolve().parent / "fixtures" / "ekstre_sekil_sinamasi" / "uret.py"

# Dosya yönü kendinden söyleyemeyince sorulan sorunun nedeni (doğru neden: kullanıcı doğru soruyu görür)
BEKLENEN_NEDEN = {
    "01_tek_isaretli_bakiyesiz.csv": "sign_unconfirmed",
    "03_borc_alacak_bakiyesiz.csv": "convention_unverified",
    "05_borc_alacak_bakiyeli_ters_ihracat.csv": "balance_contradicts",
    "06_tutar_ba_bayrakli_bakiyesiz.csv": "convention_unverified",
    # satırlar iç içe ve dosya hangi satırın hangi para birimine ait olduğunu hiçbir sütun ya da başlıkla söylemiyor: tek zincir, tek soru
    "12d_cok_para_birimli_ic_ice_ayirt_edilemez.csv": "balance_inconclusive",
    "12d_cok_para_birimli_ic_ice_ayirt_edilemez_xlsx.xlsx": "balance_inconclusive",
    "12d_cok_para_birimli_ic_ice_ayirt_edilemez_pdf.pdf": "balance_inconclusive",
    "15_xlsx_tek_isaretli_bakiyesiz.xlsx": "sign_unconfirmed",
    "19_pdf_borc_alacak_bakiyesiz.pdf": "convention_unverified",
    "20_pdf_satir_borc_alacak_bakiyesiz.pdf": "convention_unverified",
    "26_pdf_sag_hizali_borc_alacak_bakiyesiz.pdf": "convention_unverified",
    "27_pdf_cok_sayfali_tek_isaretli_bakiyesiz.pdf": "sign_unconfirmed",
    "28_pdf_sag_hizali_borc_alacak_ters_ihracat.pdf": "balance_contradicts",
}


def _uret():
    spec = importlib.util.spec_from_file_location("ekstre_sekil_uret", URET)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def korpus(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    hedef = tmp_path_factory.mktemp("ekstre_sekil")
    truth = _uret().uret(hedef)
    return hedef, truth


def _adlar() -> list[str]:
    # Toplama sırasında dosya üretmeden adları almak için üreticinin kurucular tablosu: ad.uzantı
    mod = _uret()
    return [f"{ad}.{uz.split('_')[0]}" for ad, (uz, _) in mod.kurucular().items()]


ADLAR = _adlar()


def _anahtar(r: dict[str, Any]) -> tuple[str, int, str, str]:
    return (str(r["transaction_date"])[:10], abs(int(r["amount_cents"])), str(r["type"]), str(r["currency"]))


async def _oku(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, yontem=dogrudan):
    hedef, truth = korpus
    patch, kabul, bekleyen = await yontem(hedef / ad, "TRY", tmp_path, monkeypatch)
    return truth[ad], patch, kabul, bekleyen


def _gercek_satirlar(t: dict[str, Any]) -> Counter:
    return Counter((d, a, y, p) for d, a, y, p in t["satirlar"])


def _kontrol_ortak(ad: str, t: dict[str, Any], kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]]) -> None:
    # 1) YANLIŞ yok: kabul edilen her satır gerçek bir hareket, aynı tarih/tutar/yön/para birimiyle, ve bir kez
    fazla = Counter(_anahtar(r) for r in kabul) - _gercek_satirlar(t)
    assert not fazla, f"{ad}: gerçekle çelişen kabul edilmiş satır(lar): {dict(fazla)}"
    # 2) bekleyen her satır nedenini taşır (sessiz boşluk yok)
    assert all(r.get("hold_reasons") for r in bekleyen), f"{ad}: nedensiz bekleyen satır"
    # 3) kabul edilen satırların para birimi açık (varsayılan TRY yalnız tabanla ve işaretli)
    assert all(r.get("currency") for r in kabul)


@pytest.mark.parametrize("ad", ADLAR)
async def test_dosya_gercege_gore_okunur_ya_da_soruyla_bekler_asla_yanlis_degil(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    t, _patch, kabul, bekleyen = await _oku(ad, korpus, tmp_path, monkeypatch)
    _kontrol_ortak(ad, t, kabul, bekleyen)
    beklenen = t["beklenen"]
    toplamlar = {r["para"]: r for r in dosya_toplamlari([*kabul, *bekleyen])}   # para birimi başına; ASLA toplanmaz

    if beklenen == "okunur":
        # her gerçek hareket kabul edildi (aynı çoklu küme), bekleyenler yalnız tutarı boş satırlar
        assert Counter(_anahtar(r) for r in kabul) == _gercek_satirlar(t)
        assert len(bekleyen) == t["tutarsiz"]
        assert all("amount_unreadable" in r["hold_reasons"] for r in bekleyen)
        assert set(toplamlar) == set(t["para"]), f"{ad}: para birimleri {set(toplamlar)} != {set(t['para'])}"
        for para, gercek in t["para"].items():
            assert toplamlar[para]["giris_kurus"] == gercek["giris"], f"{ad} {para} giriş"
            assert toplamlar[para]["cikis_kurus"] == gercek["cikis"], f"{ad} {para} çıkış"
            assert toplamlar[para]["hareket"] == gercek["satir"] + (t["tutarsiz"] if para == "TRY" else 0)
        assert sum(v["toplanamayan"] for v in toplamlar.values()) == t["tutarsiz"]   # eksik "sıfır" değil, eksik
    elif beklenen == "kismen":
        assert kabul and bekleyen, f"{ad}: kısmen okunması beklenirken kabul={len(kabul)} bekleyen={len(bekleyen)}"
        assert len(kabul) + len(bekleyen) >= t["satir"] - t["tutarsiz"], f"{ad}: satır kayboldu"
        for para, gercek in t["para"].items():   # kabul edilenler gerçeği AŞMAZ; eksik, eksik olarak görünür
            assert toplamlar[para]["giris_kurus"] <= gercek["giris"] and toplamlar[para]["cikis_kurus"] <= gercek["cikis"]
        assert set(toplamlar) <= set(t["para"])
    else:
        assert beklenen == "bekler"
        # cevapsız öneri hiçbir rakamı değiştirmez: hiçbir satır kabul edilmedi, hiçbir toplam oluşmadı
        assert kabul == [], f"{ad}: soru cevapsızken {len(kabul)} satır kabul edildi"
        assert bekleyen, f"{ad}: ne kabul ne bekleyen satır"
        assert all(r["giris_kurus"] == 0 and r["cikis_kurus"] == 0 for r in toplamlar.values())
        sorular = [r for r in bekleyen if r.get("direction_question")]
        assert len(sorular) == 1, f"{ad}: dosya için TEK soru beklenirdi, {len(sorular)} var"
        nedenler = {(r.get("direction_file") or {}).get("reason") for r in bekleyen}
        assert nedenler == {BEKLENEN_NEDEN[ad]}, f"{ad}: soru nedeni {nedenler}"
        # satır sayısı kaybolmadı: her gerçek hareket bekleyende
        assert len(bekleyen) == t["satir"]


@pytest.mark.parametrize("ad", ADLAR)
async def test_para_birimleri_ayri_kalir_hicbir_toplam_tl_ile_dolari_birlestirmez(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    t, _patch, kabul, bekleyen = await _oku(ad, korpus, tmp_path, monkeypatch)
    for r in dosya_toplamlari([*kabul, *bekleyen]):
        assert r["para"] in (None, *t["para"]), f"{ad}: gerçekte olmayan para birimi {r['para']}"
    if len(t["para"]) > 1 and kabul:
        assert {r["currency"] for r in kabul} == {k for k in t["para"] if any(x["currency"] == k for x in kabul)}


async def test_bakiye_ters_yonu_gosterince_dosya_tersine_cevrilmez_sorulur(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Borç/Alacak bankanın defter gözüyle yazılmış (ters ihracat) ve bakiye bunu gösteriyor: bakiye yalnız SORU doğurur, işaret sessizce çevrilmez."""
    ad = "05_borc_alacak_bakiyeli_ters_ihracat.csv"
    t, _p, kabul, bekleyen = await _oku(ad, korpus, tmp_path, monkeypatch)
    assert kabul == []                                   # okunan yön de, bakiyenin gösterdiği yön de kabul edilmedi
    soru = next(r for r in bekleyen if r.get("direction_question"))
    assert soru["direction_file"]["reason"] == "balance_contradicts"
    assert {r["direction_file"]["read"] for r in bekleyen} == {"income", "expense"}      # sütundan okunan yön gösterilir
    assert {r["direction_file"]["balance"] for r in bekleyen} == {"income", "expense"}   # bakiyenin gösterdiği yön de
    for r in bekleyen:
        assert r["direction_file"]["read"] != r["direction_file"]["balance"]
    assert t["beklenen"] == "bekler"


async def test_sutunlari_dusen_pdf_metninde_tek_tutarin_yonu_tahmin_edilmez(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """PDF satırında boş Borç/Alacak hücresi iz bırakmaz. Muhasebe okuyucusu bu satırların HEPSİNİ gider yazıyordu (güven 0,95)."""
    ad = "20_pdf_satir_borc_alacak_bakiyesiz.pdf"
    t, _p, kabul, bekleyen = await _oku(ad, korpus, tmp_path, monkeypatch)
    assert kabul == []
    assert {(r.get("direction_file") or {}).get("reason") for r in bekleyen} == {"convention_unverified"}
    assert len(bekleyen) == t["satir"]


@pytest.mark.parametrize("ad", [
    "01_tek_isaretli_bakiyesiz.csv", "05_borc_alacak_bakiyeli_ters_ihracat.csv", "12_cok_para_birimli_hesap_hesap.csv",
    "13_bos_tutarli_satirlar.csv", "15_xlsx_tek_isaretli_bakiyesiz.xlsx",
])
async def test_yukleme_sayfasinin_yolu_dogrudan_okumayla_ayni_sonucu_verir(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.ekstre_yol import imza

    hedef, truth = korpus
    _, dk, db = await dogrudan(hedef / ad, "TRY", tmp_path, monkeypatch)
    _, yk, yb = await yukleme(hedef / ad, "TRY", tmp_path, monkeypatch)
    assert imza(dk, db) == imza(yk, yb)
    _kontrol_ortak(ad, truth[ad], yk, yb)


# ── desteklenmeyen / okunamayan dosya: kullanıcıya düz Türkçe ───────────────────────────────────────────

def test_desteklenmeyen_tur_duz_turkce_soyler_neyin_okunabildigini_de(korpus) -> None:
    with pytest.raises(FileValidationError) as exc:
        validate_extension("docx")
    mesaj = str(exc.value)
    assert "desteklenmiyor" in mesaj and "Excel" in mesaj and "CSV" in mesaj and "PDF" in mesaj
    assert "[" not in mesaj and "'" not in mesaj          # bir Python listesi değil, bir cümle


async def test_okunamayan_pdf_hata_sayfasi_degil_aciklayan_bir_cumle_verir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.agents.data_ingestion import run_data_ingestion
    from app.agents.state import AgentRunConfig

    bozuk = tmp_path / "bozuk.pdf"
    bozuk.write_bytes(b"%PDF-1.4\nbu bir PDF degil")
    sonuc = await run_data_ingestion({"file_path": str(bozuk), "file_type": "pdf", "job_id": "j"}, AgentRunConfig())
    assert sonuc.ok is False
    assert "PDF okunamadı" in sonuc.detail and "yeniden" in sonuc.detail     # ne olduğu ve ne yapılacağı Türkçe
    assert not (sonuc.patch or {}).get("transactions")                       # sessiz boş başarı değil


async def test_dis_kapi_docx_dosyasini_neyin_okunabildigini_soyleyerek_reddeder() -> None:
    from app.services.ingest import ekle

    sonuc = await ekle._kapida_kontrol("rapor.docx", b"PK\x03\x04 sahte")
    assert sonuc["durum"] == ekle.REDDEDILDI
    assert "Excel" in sonuc["mesaj"] and "PDF" in sonuc["mesaj"]


def test_gercek_dosyasi_dosyayi_yazmadan_hesaplanir_ve_json_okunur(korpus) -> None:
    """Üretici kendi gerçeğini kendi hareket listesinden hesaplar: giriş/çıkış, satırlarla tutarlı."""
    _, truth = korpus
    assert len(truth) == len(ADLAR) >= 12
    for ad, t in truth.items():
        for para, g in t["para"].items():
            rows = [x for x in t["satirlar"] if x[3] == para]
            assert g["giris"] == sum(a for _, a, y, _ in rows if y == "income"), ad
            assert g["cikis"] == sum(a for _, a, y, _ in rows if y == "expense"), ad
            assert g["satir"] == len(rows), ad
    assert json.loads((korpus[0] / "truth.json").read_text(encoding="utf-8")).keys() == truth.keys()
