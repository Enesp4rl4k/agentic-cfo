"""ORAKEL KORUMASI kanıtı: varsayılan para birimiyle kabul edilen hiçbir satır için ana dalın para birimi tespiti başka bir para birimi okumaz.

`ana_surum_para_birimi`, `origin/master`'ın `_detect_currency` işlevidir (değişmeden, 4d3f83c7). Bu dosya, derlemin TÜM fixture'ları
(ve `xlsx_statements` örnekleri) için, taban TRY ve taban YOK iken şunu doğrular:

- değişmez: `currency_assumed` ile KABUL edilmiş satır varsa, ana dalın oracle'ı belgenin metninden (`patch["raw_text"]`, ana dalın
  verdiği girdi) o para birimini ya da hiçbir şeyi okur; FARKLI bir para birimi okuyorsa satır bekler;
- `RAW_PREFIX` işareti (yerinde yeniden yazılan hücrenin ham hali) hiçbir saklanan alana, açıklamaya ya da dışa aktarıma sızmaz.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.parsers.direction import RAW_PREFIX
from app.services.ingest.ana_surum_para_birimi import ana_surum_para_birimi
from app.services.ingest.para_beyani import anmalar, baslik_beyani
from app.services.ingest.rows import IC_ISARETLER
from tests.ekstre_yol import KLASOR, ORNEKLER, dogrudan, dosyalar, imza, ornekler, yukleme

# Varsayılan: her ailenin en küçüğü + risk taşıyan ailelerden örnekler; hepsi için EKSTRE_TAM=1 (bkz. tests/ekstre_yol.py).
# MT940 is not a table the old reader could open: only the upload path (which converts it) reads it, so there is no "direct
# reading" to be equal to. Its own tests: tests/test_mt940.py.
DOSYALAR = [d for d in dosyalar() if not d.startswith("mt940")]
DOSYALAR_2 = [d for d in ornekler() if not d.startswith("mt940")]


async def _kontrol(yol: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for taban in ("TRY", None):
        sonuclar = {}
        for yontem in (dogrudan, yukleme):
            patch, kabul, bekleyen = await yontem(yol, taban, tmp_path, monkeypatch)
            sonuclar[yontem.__name__] = imza(kabul, bekleyen)
            # ana dalın girdisi: doğrudan yolda belgenin metni, yükleme yolunda özgün dosyanın metni (readers.kaynak_metni)
            orakel = ana_surum_para_birimi(patch["oracle_metni"])
            etiket = f"{yol.name} {yontem.__name__} taban={taban}"
            for r in kabul:
                if r.get("currency_assumed"):
                    assert orakel in (None, r["currency"]), f"{etiket}: varsayılan {r['currency']} ile kabul, ana dal {orakel} okurdu"
            # taban YOK: ana dal bir para birimi okuyor ve satır açık bir para birimi söylemiyorsa satır `currency_unknown` olamaz
            # (şirket para birimi sonradan onaylanınca o para birimiyle serbest kalırdı)
            if taban is None and orakel:
                for r in bekleyen:
                    assert "currency_unknown" not in (r.get("hold_reasons") or []) or r.get("currency_unreadable"), f"{etiket}: {r}"
            # hiçbir iç işaret saklanan alana, açıklamaya ya da dışa aktarıma sızmaz
            for r in (*kabul, *bekleyen):
                sizan = [k for k in IC_ISARETLER if k in str(r) or k in str(r.get("raw_text", ""))]
                assert not sizan, f"{etiket}: iç işaret sızdı {sizan}"
            assert RAW_PREFIX not in str({k: v for k, v in patch.items() if k != "raw_text"})
            # belgenin kendi metni de (denetim izi, sohbet dizini) iç sütun adlarını taşımaz
            assert not any(k in str(patch.get("raw_text", "")) for k in IC_ISARETLER), f"{etiket}: belge metninde iç işaret"
        # YOL EŞDEĞERLİĞİ: yükleme sayfasının yolu (dosyayı normalleştirir) doğrudan okumayla aynı sonucu verir
        assert sonuclar["yukleme"] == sonuclar["dogrudan"], f"{yol.name} taban={taban}: yükleme yolu doğrudan okumadan farklı"


@pytest.mark.parametrize("dosya", DOSYALAR)
async def test_varsayilan_para_birimiyle_kabul_ana_dalin_okudugundan_farkli_olamaz(dosya: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    await _kontrol(KLASOR / dosya, tmp_path, monkeypatch)


@pytest.mark.parametrize("dosya", DOSYALAR_2)
async def test_ornek_ekstrelerde_de_ayni_degismez(dosya: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    await _kontrol(ORNEKLER / dosya, tmp_path, monkeypatch)


def test_orakel_ana_dalin_islevidir() -> None:
    assert ana_surum_para_birimi("Hesap Para Birimi: USD") == "USD"
    assert ana_surum_para_birimi("FAST TL ödeme") == "TRY"
    assert ana_surum_para_birimi("US DOLLAR ACCOUNT") == "USD"
    assert ana_surum_para_birimi("TL ve USD ALIŞ") is None     # iki para birimi: ana dal hiçbirini söylemez


@pytest.mark.parametrize(("satir", "beyan"), [
    ("Para Birimi: EURO", "EUR"), ("Para Birimi: Dolar", "USD"), ("Para Birimi: STERLIN", "GBP"), ("Para Birimi (AVRO)", "EUR"),
    ("Para Birimi: Türk Lirası", "TRY"), ("PARA BİRİMİ: TÜRK LİRASI", "TRY"), ("Para Birimi EURO", "EUR"),
    ("US DOLLAR ACCOUNT", None), ("EURO HESABI", None), ("Hesap No: 123 Para Birimi: USD Bakiye: 1.000,00", None),
])
def test_yazi_ile_acilmis_adlar_basliktaki_siki_beyanda_taninir(satir: str, beyan: str | None) -> None:
    assert baslik_beyani(satir) == beyan


def test_yazi_ile_acilmis_adlar_koruma_belirtecinde_taninir() -> None:
    assert anmalar("US DOLLAR ACCOUNT") == {"USD"} and anmalar("EURO HESABI") == {"EUR"} and anmalar("Dolar sterlin AVRO") == {"USD", "GBP", "EUR"}
    assert anmalar("TÜRK LİRASI") == {"TRY"} and anmalar("Atatürk Cad. No 5") == set()
