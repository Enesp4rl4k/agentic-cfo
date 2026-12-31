"""Gösterim ekstreleri (`scripts/pilot/demo_ekstre_uret.py`): tarih kayar, rakamlar kaymaz, ürün hatasız okur.

`docs/pilot/GOSTERIM-ONCESI.md` sahibine satır sayısı ve bakiye söyler; o sayılar burada sabitlenir.
"""
from __future__ import annotations

import importlib.util
import re
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

import pytest

from app.api.veri_onizleme import onizle
from app.services.ingest.ekle import Sahip
from tests.ekstre_yol import yukleme

_YOL = Path(__file__).resolve().parents[2] / "scripts" / "pilot" / "demo_ekstre_uret.py"
_spec = importlib.util.spec_from_file_location("demo_ekstre_uret", _YOL)
assert _spec is not None
assert _spec.loader is not None
uretec = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(uretec)

REFERANS = date(2026, 12, 28)
# dosya -> (hareket sayısı, açılış kuruş, kapanış kuruş)
BEKLENEN = {
    "kuzey-ekstre-3ay.csv": (93, 24_530_000, 61_049_035),
    "d8a-ilk-yatirma-devir-de.csv": (4, 0, 5_432_847),
    "e4-iban-yok.csv": (5, 6_913_000, 8_640_904),
    "e5-iban-var-ayni-satirlar.csv": (5, 6_913_000, 8_640_904),
}


@pytest.mark.parametrize("referans", [REFERANS, date(2027, 1, 1), date(2028, 3, 1)])
def test_dates_follow_the_reference_day_and_figures_do_not(referans):
    dosyalar = uretec.uret(referans)
    assert sorted(dosyalar) == sorted(BEKLENEN)
    assert uretec.uret(referans) == dosyalar
    for ad, metin in dosyalar.items():
        o = uretec.ozet(metin)  # bakiye zinciri tutmazsa hata verir
        assert (o["satir"], o["acilis"], o["kapanis"]) == BEKLENEN[ad], ad
        assert o["son"] == referans - timedelta(days=1), ad


def test_row_spacing_is_the_template_s():
    def araliklar(metin: str) -> list[int]:
        gunler = [uretec._gun(s[0]) for s in uretec._satirlar(metin)]
        return [(b - a).days for a, b in pairwise(gunler)]

    for ad, metin in uretec.uret(REFERANS).items():
        assert araliklar(metin) == araliklar((uretec.SABLON / ad).read_text(encoding="utf-8")), ad


def test_no_iban_passes_its_checksum():
    ibanlar = [i for m in uretec.uret(REFERANS).values() for i in re.findall(r"TR\d{24}", m)]
    assert len(set(ibanlar)) == 3
    for iban in ibanlar:
        assert int("".join(str(int(c, 36)) for c in iban[4:] + iban[:4])) % 97 != 1, iban


def test_a_broken_balance_is_refused():
    with pytest.raises(ValueError):
        uretec.ozet("01.12.2026;a;;1,00;1,00\n02.12.2026;b;;1,00;3,00\n")


def test_the_command_needs_a_reference_day(capsys):
    with pytest.raises(SystemExit):
        uretec.main([])
    assert "--referans" in capsys.readouterr().err


@pytest.mark.parametrize("ad", sorted(BEKLENEN))
async def test_the_product_reads_the_file_without_holding_a_row_in_preview(ad, tmp_path):
    yol = next(y for y in uretec.yaz(tmp_path, REFERANS) if y.name == ad)
    sonuc = (await onizle(None, Sahip(None, "u"), [(ad, yol.read_bytes())]))["dosyalar"][0]
    assert sonuc["durum"] == "onizleme", sonuc
    sayilar = sonuc["onizleme"]["sayilar"]
    assert sayilar["okunan"] == BEKLENEN[ad][0]
    if ad == "kuzey-ekstre-3ay.csv":
        assert (sayilar["kabul"], sayilar["bekleyen"]) == (93, 0)


async def test_the_saved_main_statement_is_the_one_on_the_page(tmp_path, monkeypatch):
    yol = next(y for y in uretec.yaz(tmp_path, REFERANS) if y.name == "kuzey-ekstre-3ay.csv")
    _patch, kabul, bekleyen = await yukleme(yol, None, tmp_path, monkeypatch)
    assert (len(kabul), len(bekleyen)) == (93, 0)
    assert max(str(r["transaction_date"])[:10] for r in kabul) == "2026-12-27"
    assert sum(r["amount_cents"] * (1 if r["type"] == "income" else -1) for r in kabul) == 61_049_035 - 24_530_000


def test_output_folder_must_stay_under_repo_or_home(tmp_path, monkeypatch):
    monkeypatch.setattr(uretec.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(uretec.tempfile, "gettempdir", lambda: str(tmp_path))
    yollar = uretec.yaz(tmp_path / "cikti", REFERANS)
    assert sorted(y.name for y in yollar) == sorted(BEKLENEN)
    disari = tmp_path.parent / (tmp_path.name + "-disari")
    with pytest.raises(ValueError):
        uretec.yaz(disari, REFERANS)
    assert not disari.exists()
