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
    assert [p.name for p in job_files(str(d / "document.csv"))] == ["document.csv", "kaynak.csv", "kaynak.txt", "kaynak.xlsx"]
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
