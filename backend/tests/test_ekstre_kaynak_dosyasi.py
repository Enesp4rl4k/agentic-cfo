"""Yükleme yolunun sakladığı özgün ekstre (`kaynak.<uzantı>`): silinmesi, okunamazlığı ve satır/sütun kanıtı.

- bir işin dosyasını silen HER yer ortak yardımcıdan (`ingest.job_files`) siler: özgün banka ekstresi işten ya da saklama süresinden uzun yaşamaz;
- özgün okunamıyorsa iş düşmez ve normalleştirilmiş metne güvenilmez: kendi para birimi olmayan satırlar BEKLER;
- sütun adındaki para birimi ve başlık satırları yükleme yolunda da doğrudan okumayla aynı sonucu verir.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import pytest_asyncio

import app.database as database
from app.config import get_settings
from app.models.analysis_job import AnalysisJob, JobStatus
from app.services.ingest.job_files import job_files, remove_job_files
from tests.api_helpers import arka_plan_bitsin, bellek_istemcisi
from tests.ekstre_yol import _oku, imza, yukleme


def _is_dizini(kok: Path, ad: str = "job1") -> Path:
    d = kok / "uploads" / ad
    d.mkdir(parents=True)
    (d / "document.csv").write_text("a;b\n", encoding="utf-8")
    (d / "kaynak.xlsx").write_bytes(b"PK")
    (d / "baska.pdf").write_bytes(b"%PDF")        # adı sabit listede yok: dokunulmaz
    return d


def test_yardimci_kayitli_dosyayi_ve_yanindaki_ozgun_dosyayi_siler_baskasina_dokunmaz(tmp_path: Path) -> None:
    d = _is_dizini(tmp_path)
    assert [p.name for p in job_files(str(d / "document.csv"))] == ["document.csv", "kaynak.csv", "kaynak.txt", "kaynak.xlsx", "kaynak.xls", "kaynak.mt940"]
    assert remove_job_files(str(d / "document.csv")) == 2
    assert sorted(p.name for p in d.iterdir()) == ["baska.pdf"]


def test_yardimci_document_olmayan_dosyanin_yanina_bakmaz(tmp_path: Path) -> None:
    (tmp_path / "kaynak.csv").write_text("x", encoding="utf-8")
    (tmp_path / "j_demo.csv").write_text("x", encoding="utf-8")
    assert remove_job_files(str(tmp_path / "j_demo.csv")) == 1 and (tmp_path / "kaynak.csv").exists()


def test_saklama_temizligi_ozgun_ekstreyi_de_siler(tmp_path: Path) -> None:
    """RETENTION_UPLOAD_DAYS: özgün ekstre saklama tarihinden sonra kalmaz (`retention._remove_raw_file`)."""
    from app.services.privacy import retention

    d = _is_dizini(tmp_path)
    retention._remove_raw_file(tmp_path.resolve(), str(d / "document.csv"))
    assert not (d / "document.csv").exists() and not (d / "kaynak.xlsx").exists() and (d / "baska.pdf").exists()


def test_saklama_temizligi_depo_disindaki_dosyaya_dokunmaz(tmp_path: Path) -> None:
    from app.services.privacy import retention

    depo, dis = tmp_path / "depo", tmp_path / "dis"
    depo.mkdir()
    d = _is_dizini(dis)
    retention._remove_raw_file(depo.resolve(), str(d / "document.csv"))
    assert (d / "document.csv").exists() and (d / "kaynak.xlsx").exists()


@pytest_asyncio.fixture
async def ortam(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path))
    async with bellek_istemcisi() as c:
        monkeypatch.setattr(database, "get_session_factory", lambda eng=None: c._maker)
        yield c, tmp_path
        await arka_plan_bitsin()


async def test_demo_temizligi_ozgun_ekstreyi_de_siler(ortam) -> None:
    from app.services import demo_nakit

    c, tmp_path = ortam
    d = _is_dizini(tmp_path)
    async with c._maker() as db:
        job = AnalysisJob(filename="x.csv", file_path=str(d / "document.csv"), file_type="csv", status=JobStatus.COMPLETED)
        db.add(job)
        await db.commit()
        await demo_nakit._isleri_sil(db, "org", [job.id])
    assert not (d / "document.csv").exists() and not (d / "kaynak.xlsx").exists() and (d / "baska.pdf").exists()


# ── özgün okunamıyor ──────────────────────────────────────────────────────────

NORMAL = "\n".join(["tarih;açıklama;gelen;giden;bakiye", "2026-03-01;KIRA;;100.00;900.00", "2026-03-02;MAAS;250.00;;1150.00", ""])


async def test_okunamayan_ozgun_isi_dusurmez_para_birimi_kaniti_yok_satirlar_bekler(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "document.csv").write_text(NORMAL, encoding="utf-8")
    (tmp_path / "kaynak.xlsx").write_bytes(b"PK\x03\x04bozuk")
    _, kabul, bekleyen = await _oku(tmp_path / "document.csv", monkeypatch, "TRY")
    assert not kabul and len(bekleyen) == 2
    assert all("currency_unreadable" in r["hold_reasons"] and not r.get("currency") for r in bekleyen)


async def test_ozgun_hic_yoksa_eski_davranis_surer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tek sessiz geri dönüş: özgün dosyası hiç saklanmamış iş (bu değişiklikten önce yüklenen) kendi metnini kullanır."""
    (tmp_path / "document.csv").write_text(NORMAL, encoding="utf-8")
    _, kabul, bekleyen = await _oku(tmp_path / "document.csv", monkeypatch, "TRY")
    assert len(kabul) == 2 and not bekleyen, [r.get('hold_reasons') for r in bekleyen]
    assert all(r["currency"] == "TRY" and r["currency_assumed"] for r in kabul)


# ── sütun adındaki para birimi ve başlık satırı: yükleme == doğrudan ─────────────────────────────────────────────

SUTUN_USD = ("Tarih;Açıklama;Tutar (USD);Bakiye\n01.03.2026;FAST TL KOMISYON;-10,00;990,00\n02.03.2026;ODEME A;-20,00;970,00\n"
             "03.03.2026;ODEME B;50,00;1020,00\n04.03.2026;ODEME C;-5,00;1015,00\n")
BASLIK_EUR = ("ÖRNEK BANK - Hesap Hareketleri (TL karşılığı gösterilmez)\nTarih;Açıklama;Tutar;Bakiye (EUR)\n"
              "01.03.2026;ODEME A;-10,00;990,00\n02.03.2026;ODEME B;-20,00;970,00\n03.03.2026;ODEME C;50,00;1020,00\n04.03.2026;ODEME D;-5,00;1015,00\n")


@pytest.mark.parametrize(("ad", "metin"), [("sutun_usd.csv", SUTUN_USD), ("baslik_eur.csv", BASLIK_EUR)])
async def test_sutun_adindaki_para_birimi_yukleme_yolunda_da_okunur(ad: str, metin: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.ekstre_yol import dogrudan

    yol = tmp_path / ad
    yol.write_text(metin, encoding="utf-8")
    for taban in ("TRY", None):
        _, k1, b1 = await dogrudan(yol, taban, tmp_path, monkeypatch)
        _, k2, b2 = await yukleme(yol, taban, tmp_path, monkeypatch)
        assert imza(k2, b2) == imza(k1, b1), f"{ad} taban={taban}"
        assert all(r["currency"] != "TRY" for r in k2), f"{ad} taban={taban}: TRY kabul edildi"


# ── çelişen belge düzeyi kanıt: BEKLER, asla kabul edilmez ─────────────────────────────────────────────────────

def _ekstre(baslik: str, ust: str = "", tutar: str = "Tutar", hucre: str = "", ek: str = "") -> str:
    """Dört hareketli, noktalı virgüllü ekstre; `ust` tablonun üstündeki başlık satırı, `hucre` ilk satırın tutar eki."""
    satirlar = ["05.01.2026;ODEME R001 a;1.234,50" + hucre + ";11.234,50", "06.01.2026;ODEME R002 b;-10,00;11.224,50",
                "14.01.2026;ODEME R003 c;2.500,00;13.724,50", "20.01.2026;ODEME R004 d;-450,75;13.273,75"]
    ust_blok = [ust, ""] if ust else []
    if ek:   # beşinci, para sütunu olmayan sütun (bir kur, bir karşılık)
        satirlar = [f"{x};35,10" for x in satirlar]
    return chr(10).join([*ust_blok, f"İşlem Tarihi;Açıklama;{tutar};{baslik}" + (f";{ek}" if ek else ""), *satirlar, ""])


# ad -> (dosya metni, beklenen: kabul edilen para birimi ya da None = hepsi bekler)
CELISKI = {
    "usd_baslik_eur_sutun": (_ekstre("Bakiye", "USD HESABI HAREKETLERI", "Tutar (EUR)"), None),
    "euro_baslik_usd_sutun": (_ekstre("Bakiye", "EURO HESABI HAREKETLERI", "Tutar (USD)"), None),
    "hesap_no_usd_eur_sutun": (_ekstre("Bakiye", "Hesap No: 12345 USD", "Tutar (EUR)"), None),
    "usd_baslik_usd_sutun_kontrol": (_ekstre("Bakiye", "USD HESABI HAREKETLERI", "Tutar (USD)"), "USD"),
    "yalniz_tutar_usd": (_ekstre("Bakiye", "", "Tutar (USD)"), "USD"),
    "yalniz_bakiye_eur": (_ekstre("Bakiye (EUR)", "", "Tutar"), "EUR"),
    "tutar_dolar_simgesi": (_ekstre("Bakiye", "", "Tutar ($)"), "USD"),
    "kur_usd_tl_baslik": (_ekstre("Bakiye", "Para Birimi: TL", "Tutar", ek="Kur (USD)"), "TRY"),
    "karsilik_usd_yaninda_tutar_tl": (_ekstre("Bakiye", "", "Tutar (TL)", ek="Karşılık (USD)"), "TRY"),
}


@pytest.mark.parametrize("ad", sorted(CELISKI))
async def test_celisen_belge_duzeyi_kanit_bekler_uyumlu_olan_kabul_edilir(ad: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Başlık bir para birimi, sütun adı başka birini söylüyorsa satırlar BEKLER (yükleme ve doğrudan yol, taban TRY ve YOK); tek başına
    sütun adı, uyumlu başlık, simge ve başka sütunun adı eskisi gibi çalışır."""
    from tests.ekstre_yol import dogrudan

    metin, beklenen = CELISKI[ad]
    yol = tmp_path / f"{ad}.csv"
    yol.write_text(metin, encoding="utf-8")
    for taban in ("TRY", None):
        _, k1, b1 = await dogrudan(yol, taban, tmp_path, monkeypatch)
        _, k2, b2 = await yukleme(yol, taban, tmp_path, monkeypatch)
        assert imza(k2, b2) == imza(k1, b1), f"{ad} taban={taban}: yollar farklı"
        if beklenen is None:
            assert not k1 and len(b1) == 4, f"{ad} taban={taban}: kabul edildi {[r['currency'] for r in k1]} {[r.get('hold_reasons') for r in b1]}"
            assert all(not r.get("currency") for r in b1)
        elif taban or ad.startswith(("yalniz", "tutar_dolar", "usd_baslik_usd")) or ad in ("kur_usd_tl_baslik", "karsilik_usd_yaninda_tutar_tl"):
            assert len(k1) == 4 and {r["currency"] for r in k1} == {beklenen}, f"{ad} taban={taban}: {[r['currency'] for r in k1]} {[r.get('hold_reasons') for r in b1]}"


async def test_satirin_kendi_hucresindeki_para_birimi_yalniz_o_satiri_bekletir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`Tutar (USD)` sütununda bir satırın hücresi EUR yazıyorsa yalnız o satır bekler, diğerleri USD kabul edilir."""
    from tests.ekstre_yol import dogrudan

    yol = tmp_path / "hucre_eur.csv"
    yol.write_text(_ekstre("Bakiye", "", "Tutar (USD)", " EUR"), encoding="utf-8")
    for taban in ("TRY", None):
        _, k1, b1 = await dogrudan(yol, taban, tmp_path, monkeypatch)
        _, k2, b2 = await yukleme(yol, taban, tmp_path, monkeypatch)
        assert imza(k2, b2) == imza(k1, b1)
        assert len(b1) == 1 and {r["currency"] for r in k1} <= {"USD"}


def test_belge_metni_yalniz_ic_sutun_adlarini_ayiklar_kullanici_metnine_dokunmaz() -> None:
    from app.services.ingest.rows import belge_metni

    metin = chr(10).join(["tarih;tutar;__belirsiz_tarih;__hucre_para", "__belirsiz_tarih notu R001;5;;"])
    assert belge_metni(metin) == chr(10).join(["tarih;tutar;;", "__belirsiz_tarih notu R001;5;;"])


# ── çelişki başlıkta değil, sayfanın başka bir yerinde anılıyor ──────────────────────────────────────────────────────

_BASLIK3 = "İşlem Tarihi;Açıklama;Giden (EUR);Gelen (EUR);Bakiye (EUR)"
_SATIRLAR3 = ["05.01.2026;ODEME R001 a;;1.234,50;11.234,50", "06.01.2026;ODEME R002 b;10,00;;11.224,50",
              "14.01.2026;ODEME R003 c;;2.500,00;13.724,50", "20.01.2026;ODEME R004 d;450,75;;13.273,75"]


def _tablo3(alt: list[str] | None = None, ara: str = "", baslik: str = _BASLIK3, ust: str = "") -> list[str]:
    """Başlık + 4 hareket (EUR sütunları); `ara` başlıkla ilk satır arası, `alt` son satırın altı, `ust` tablonun üstü."""
    return [*([ust, ""] if ust else []), baslik, *([ara] if ara else []), *_SATIRLAR3, *(alt or [])]


COKSAYFA = {
    "c07_tarihli_not_satiri": _tablo3(["31.01.2026;Bilgi: tüm tutarlar USD cinsindendir;;;"]),
    "c05_alt_bilgi": _tablo3(["Bu hesap USD hesabıdır"]),
    "c06_devreden_satiri": _tablo3(ara="Devreden bakiye USD;;;;"),
    "c15_aciklama_sutunu_usd": _tablo3(baslik="İşlem Tarihi;Açıklama (USD);Giden (EUR);Gelen (EUR);Bakiye (EUR)"),
    "uzun_baslik_sonda_usd": _tablo3(ust="Hesap hareketleri " + "ek bilgi " * 600 + "USD HESABI"),
}
# nötr kontroller: hareket satırının KENDİ açıklaması başka bir para birimi andığında sayfa topluca bekletilmez
KONTROL3 = {
    "hareket_aciklamasinda_usd": ([*_tablo3()[:1], "05.01.2026;USD ALIS R001 a;;1.234,50;11.234,50", *_SATIRLAR3[1:]], "EUR"),
    "uyumlu_not": (_tablo3(["31.01.2026;Bilgi: tüm tutarlar EUR cinsindendir;;;"]), "EUR"),
}


def _csv3(satirlar: list[str]) -> str:
    return chr(10).join([*satirlar, ""])


def _xlsx3(yol: Path, satirlar: list[str]) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for s in satirlar:
        ws.append(s.split(";"))
    wb.save(yol)


@pytest.mark.parametrize("bicim", ["csv", "xlsx"])
@pytest.mark.parametrize("ad", sorted(COKSAYFA))
async def test_sayfanin_baska_yerinde_anilan_para_birimi_celiskiyse_bekler(ad: str, bicim: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Altbilgi, tarihli bilgi satırı, başlıkla ilk satır arasındaki satır, tutar olmayan sütunun adı ya da uzun bir başlığın kuyruğu: sütun
    adı EUR derken sayfanın başka bir yeri USD diyorsa satırlar BEKLER (iki yol, iki taban)."""
    from tests.ekstre_yol import dogrudan

    if bicim == "xlsx" and ad not in ("c05_alt_bilgi", "c06_devreden_satiri", "c07_tarihli_not_satiri"):
        pytest.skip("xlsx: c05, c06, c07")
    yol = tmp_path / f"{ad}.{bicim}"
    if bicim == "csv":
        yol.write_text(_csv3(COKSAYFA[ad]), encoding="utf-8")
    else:
        _xlsx3(yol, COKSAYFA[ad])
    for taban in ("TRY", None):
        _, k1, b1 = await dogrudan(yol, taban, tmp_path, monkeypatch)
        _, k2, b2 = await yukleme(yol, taban, tmp_path, monkeypatch)
        assert imza(k2, b2) == imza(k1, b1), f"{ad} {bicim} taban={taban}: yollar farklı"
        assert not k1 and len(b1) >= 4, f"{ad} {bicim} taban={taban}: kabul edildi {[r['currency'] for r in k1]}"


@pytest.mark.parametrize("ad", sorted(KONTROL3))
async def test_hareket_satirinin_kendi_aciklamasi_ya_da_uyumlu_not_sayfayi_bekletmez(ad: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.ekstre_yol import dogrudan

    satirlar, para = KONTROL3[ad]
    yol = tmp_path / f"{ad}.csv"
    yol.write_text(_csv3(satirlar), encoding="utf-8")
    for taban in ("TRY", None):
        _, k1, b1 = await dogrudan(yol, taban, tmp_path, monkeypatch)
        _, k2, b2 = await yukleme(yol, taban, tmp_path, monkeypatch)
        assert imza(k2, b2) == imza(k1, b1), f"{ad} taban={taban}"
        assert len(k1) == 4 and {r["currency"] for r in k1} == {para}, f"{ad} taban={taban}: {[r['currency'] for r in k1]}"


# ── ilk ve son hareket ARASINDA başka bir para birimi anan satır ─────────────────────────────────────────────────────


def _ortada(satir: str | list[str]) -> list[str]:
    """Dört EUR hareketin ikinci ile üçüncüsü arasına `satir` (ya da satırlar) konur."""
    return [_BASLIK3, *_SATIRLAR3[:2], *([satir] if isinstance(satir, str) else satir), *_SATIRLAR3[2:]]


ORTADA = {
    "m1_hesap_usd_hesabidir": _ortada("Bu hesap USD hesabıdır;;;;"),
    "m2_tarihli_not": _ortada("15.01.2026;Bilgi: tüm tutarlar USD cinsindendir;;;"),
    "m3_alt_hesap_usd": _ortada("Alt Hesap: USD Vadesiz;;;;"),
    "m4_ikinci_hesap_blogu": _ortada(["HESAP 2 - USD HESABI;;;;", "İşlem Tarihi;Açıklama;Giden (USD);Gelen (USD);Bakiye (USD)"]),
    "m5_siki_hesap_para_birimi": _ortada("Hesap Para Birimi: USD;;;;"),
    "m7_usd_hesabi_hareketleri": _ortada("USD HESABI HAREKETLERI;;;;"),
    "a1_bos_ilk_hucre_beyan": _ortada(";Bu hesap USD hesabıdır;;;"),   # devam satırına benzeyen ama rakamsız bir beyan
    "a2_bos_ilk_hucre_beyan_rakamli": _ortada(";Bu hesap USD hesabıdır 2026;;;"),   # rakam var, ama para birimi bir tutara bağlı değil
}


@pytest.mark.parametrize("bicim", ["csv", "xlsx"])
@pytest.mark.parametrize("ad", sorted(ORTADA))
async def test_ilk_ve_son_hareket_arasindaki_celiskili_satir_sayfayi_bekletir(ad: str, bicim: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.ekstre_yol import dogrudan

    if bicim == "xlsx" and not ad.startswith(("m1", "m4")):
        pytest.skip("xlsx: m1 (x1), m4")
    yol = tmp_path / f"{ad}.{bicim}"
    if bicim == "csv":
        yol.write_text(_csv3(ORTADA[ad]), encoding="utf-8")
    else:
        _xlsx3(yol, ORTADA[ad])
    for taban in ("TRY", None):
        _, k1, b1 = await dogrudan(yol, taban, tmp_path, monkeypatch)
        _, k2, b2 = await yukleme(yol, taban, tmp_path, monkeypatch)
        assert imza(k2, b2) == imza(k1, b1), f"{ad} {bicim} taban={taban}: yollar farklı"
        assert not k1, f"{ad} {bicim} taban={taban}: kabul edildi {[r['currency'] for r in k1]}"


async def test_rakamli_devam_satiri_hala_hareketin_devamidir_rakamsiz_bos_hucreli_beyan_degil(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`;USD 1.000,00 KUR 35,12;;` (tarih hücresi boş, rakam var) hareketin açıklamasıdır: EUR kabul. Aynı yerde rakamsız `;Bu hesap USD
    hesabıdır;;` bekler."""
    from tests.ekstre_yol import dogrudan

    yol = tmp_path / "devam.csv"
    yol.write_text(_csv3(_ortada(";USD 1.000,00 KUR 35,12;;;")), encoding="utf-8")
    for taban in ("TRY", None):
        _, k1, b1 = await dogrudan(yol, taban, tmp_path, monkeypatch)
        _, k2, b2 = await yukleme(yol, taban, tmp_path, monkeypatch)
        assert imza(k2, b2) == imza(k1, b1)
        assert len(k1) == 4 and {r["currency"] for r in k1} == {"EUR"}, f"taban={taban}: {[r['currency'] for r in k1]}"
