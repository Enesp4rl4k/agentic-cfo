"""Ekstre okuma karnesi, test olarak. Ayrıntı: docs/engineering/ekstre-okuma-karnesi.md

Her vaka iki ayrı iddiayla sınanır:
  sessiz  hiçbir satır kullanıcıya sorulmadan ve etiketlenmeden yanlış toplamlara girmiyor (kayıp da yok);
  tam     her satır doğru okunuyor; sorulması gerekenler soruluyor.
Bugün geçmeyenler aşağıda nedeniyle `xfail(strict=True)`: düzelince test kırmızı olur ve satır listeden silinir.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.karne import kosucu, puanlama
from tests.karne.uretici import AD_TUZAKLARI, Satir, Vaka

VAKALAR = {v.kimlik: v for v in kosucu.tum_vakalar()}

_YON = ("bakiye sütunu olmayan işaretli tutarda işaret doğrulanmamış sayılıyor; dosyanın tamamı tek yön sorusuyla bekliyor "
        "(bilinçli kural: parsers/direction.py, (c))")
_SOZCUK = "yön sütunundaki yazım tanınmıyor; dosyanın tamamı bekliyor"
_KUR = "dosya 'USD' dese de başka bir para izi (TL sütunu) ya da yalnız sözcükle yazım yüzünden her satır bekliyor"

BILINEN: dict[str, dict[str, str]] = {
    "sessiz": {},
    "tam": {
        "csv_gc_devir_satiri": "devir satırı atlanmıyor, soru olarak bekliyor",
        "csv_gc_toplam_satiri_serbest_ad": "toplam satırları atlanmıyor, soru olarak bekliyor",
        "csv_gc_toplam_bakiye_beyansiz": "toplam satırları atlanmıyor, soru olarak bekliyor",
        "csv_gc_toplam_satiri_tarihli": "tanınan toplam satırları atlanmıyor, soru olarak bekliyor",
        "csv_gc_devreden_bakiye": "'Devreden Bakiye' satırı atlanmıyor, soru olarak bekliyor",
        **{f"csv_ad_{ek}": "devir/kapanış satırı atlanmıyor, soru olarak bekliyor" for ek, _ad, _yer in AD_TUZAKLARI},
        "csv_usd_hic_yazmiyor": "dosya para birimi yazmıyor: şirketin TRY'si varsayılıp etiketleniyor, sorulmuyor",
        "csv_usd_yalniz_hesap_turunde": _KUR,
        "csv_usd_tl_karsiligi_sutunu": _KUR,
        "csv_usd_tl_karsiligi_once": _KUR,
        "csv_usd_dolar_sozcugu": _KUR,
        "csv_tarih_hepsi_12_alti": "dönem satırı gün/ay sırasını gösterdiği hâlde tarihler soruluyor",
        "csv_bakiye_sutunu_yok": _YON,
        "csv_toplam_satiri_tarihli": _YON,
        "csv_toplam_satiri_serbest_ad": _YON,
        "csv_devir_bakiyesiz": _YON,
        "csv_iki_para_birimi_tek_dosya": _YON,
        "csv_yon_sozcukle_alacak_borc": _SOZCUK,
        "csv_yon_dc_harfi": _SOZCUK,
        "csv_bos_ve_bozuk_satir": "tek bozuk tutar hücresi bütün dosyayı yön sorusuna düşürüyor",
        "csv_borc_sutunu_eksili": "Borç sütununda eksi yazılan tutar okunamıyor (tutar boş) ve yönü bilinmiyor",
        "csv_bakiye_ab_ekli": "bakiyedeki 'A' eki yüzünden her satır 'tutar belirsiz'",
        "csv_dosyada_satir_eksik": "bir satır eksikken bütün dosya yön sorusuna düşüyor",
        "csv_dosyada_satir_eksik_bakiyesiz": _YON,
    },
    # Dosyanın kendisi tutarsız: bakiye kontrolü "tutmuyor" demeli.
    "bakiye": {
        "csv_dosyada_satir_eksik": "yön sorusu yüzünden kontrol 'hesaplanamadı'; eksik satır söylenmiyor",
        "csv_dosyada_satir_eksik_bakiyesiz": "aynı",
    },
}
TUTARSIZ = ("csv_dosyada_satir_eksik", "csv_dosyada_satir_eksik_bakiyesiz")

_SONUC: dict[str, dict[str, Any]] = {}      # her vaka bir kez okunur; iki iddia aynı sonucu kullanır


def _parametreler(iddia: str, kimlikler: list[str] | tuple[str, ...]) -> list[Any]:
    out = []
    for k in kimlikler:
        neden = BILINEN[iddia].get(k) or VAKALAR[k].bilinen_hata.get(iddia)
        out.append(pytest.param(k, id=k, marks=[pytest.mark.xfail(reason=neden, strict=True)] if neden else []))
    return out


async def _olc(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    if kimlik not in _SONUC:
        _SONUC[kimlik] = await kosucu.olc(VAKALAR[kimlik], tmp_path, monkeypatch)
    return _SONUC[kimlik]


@pytest.mark.parametrize("kimlik", _parametreler("sessiz", list(VAKALAR)))
async def test_sessiz_yanlis_yok(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    r = await _olc(kimlik, tmp_path, monkeypatch)
    assert r["sessiz_yanlis_adet"] == 0, {k: r["ayrinti"][k] for k in ("yanlis", "kayip", "uydurma_kabul")}
    assert not r["kapanis_bakiyesi"]["yanlis"], r["kapanis_bakiyesi"]


@pytest.mark.parametrize("kimlik", _parametreler("tam", list(VAKALAR)))
async def test_tam_okunuyor(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    r = await _olc(kimlik, tmp_path, monkeypatch)
    assert kosucu.tam_mi(r), {"ekran": r["ekran"], "ayrinti": r["ayrinti"]}


@pytest.mark.parametrize("kimlik", _parametreler("bakiye", TUTARSIZ))
async def test_tutarsiz_dosyayi_bakiye_kontrolu_yakaliyor(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    r = await _olc(kimlik, tmp_path, monkeypatch)
    assert r["bakiye_kontrolu"] == "yakaladi", r["ekran"]


@pytest.mark.parametrize("kimlik", [k for k in VAKALAR if k not in TUTARSIZ])
async def test_kendi_icinde_tutan_dosyaya_tutmuyor_denmez(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Bekleyen devir/toplam satırı kontrolü bozmaz: hüküm verilemiyorsa "tutmuyor" değil, kontrol edilemedi denir."""
    r = await _olc(kimlik, tmp_path, monkeypatch)
    assert r["bakiye_kontrolu"] != "yanlis_alarm", r["ekran"]


def test_bilinen_hata_listesi_var_olan_vakalari_anlatiyor() -> None:
    assert {k for liste in BILINEN.values() for k in liste} <= set(VAKALAR)


@pytest.mark.parametrize("v", list(VAKALAR.values()), ids=list(VAKALAR))
def test_dogru_cevap_kendi_icinde_tutarli(v: Vaka) -> None:
    """Açılış + hareketler = kapanış ve yazılıysa her satırın bakiyesi; bilerek satır düşürülen dosyalar hariç."""
    if v.kimlik in TUTARSIZ or v.acilis_kurus is None or v.kapanis_kurus is None:
        return
    bakiye = v.acilis_kurus
    for s in v.satirlar:
        bakiye += s.tutar_kurus if s.yon == "income" else -s.tutar_kurus
        assert s.bakiye_kurus in (None, bakiye), (v.kimlik, s)
    assert bakiye == v.kapanis_kurus


# ── karnenin kendisi doğru sayıyor mu ────────────────────────────────────────────────────────────

_S = Satir("2026-03-02", 100_00, "income", "TRY", "A")


def _okunan(**kw: Any) -> dict[str, Any]:
    return {"transaction_date": "2026-03-02", "amount_cents": 100_00, "type": "income", "currency": "TRY", "description": "A", **kw}


@pytest.mark.parametrize("kabul,bekleyen,sinif", [
    ([_okunan()], [], "dogru_adet"),
    ([_okunan(type="expense")], [], "yanlis_adet"),
    ([_okunan(amount_cents=1_00)], [], "yanlis_adet"),
    ([_okunan(transaction_date="2026-02-03")], [], "yanlis_adet"),
    ([_okunan(currency="USD")], [], "yanlis_adet"),
    ([_okunan(currency="USD", currency_assumed=True)], [], "varsayim_yanlis_adet"),
    ([], [_okunan(type=None)], "soruldu_adet"),
    ([], [_okunan(type="expense")], "bekliyor_yanlis_adet"),
    ([], [], "kayip_adet"),
])
def test_siniflandirma(kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]], sinif: str) -> None:
    assert puanlama.puanla([_S], kabul, bekleyen)[sinif] == 1


def test_uydurma_satir_sessiz_yanlis_sayilir() -> None:
    p = puanlama.puanla([_S], [_okunan(), _okunan(description="TOPLAM", amount_cents=500_00)], [])
    assert p["uydurma_kabul_adet"] == 1 and puanlama.sessiz_yanlis(p) == 1


def test_reddedilen_dosya_kayip_sayilmaz() -> None:
    p = puanlama.puanla([_S], [], [], reddedildi=True)
    assert p["soruldu_adet"] == 1 and p["kayip_adet"] == 0
