"""Ekran denemesi 23 Aralık: önizlemenin rakamları kendi söylediği şeyle tutmalı.

Yanıtlanmamış satır hiçbir toplama girmez (bulgu 7), sayılar tek hesaptan gelir (bulgu 5), bakiye sütunlu ekstrede kapanış
bakiyesi onaydan önce karşılaştırılabilir (bulgu 14b), tahmin "tahmini" diye söylenir (bulgu 3). Dosyalar üretilmiştir.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.api.veri_onizleme import onizle
from app.config import get_settings
from app.models.open_item import OpenItem
from app.services.cash_radar import compute_cash_radar
from app.services.ingest.bakiye_sutunu import bakiye_sutunu
from app.services.ingest.ekle import Sahip
from app.services.monday_briefing import assemble_monday_briefing
from app.services.monday_sentences import _generate_deterministic_sentences
from tests.test_ledger_category_correction import _org
from tests.test_prova7_cift_sayim import IBAN, _upload


@pytest.fixture(autouse=True)
def _ortam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)

    async def taban_yok(_org: Any) -> str | None:
        return None

    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_yok)
    monkeypatch.setattr("app.services.ingest.table.business_today", lambda: date(2026, 12, 28))


def ekstre(satirlar: list[str], basliklar: str = "Tarih;Açıklama;Borç;Alacak;Bakiye", iban: str = "") -> bytes:
    ust = ["ORNEK TEST HESABI", *([f"IBAN: {iban}"] if iban else []), "Para Birimi: TL", "", basliklar]
    return ("\r\n".join([*ust, *satirlar]) + "\r\n").encode("utf-8-sig")


DEVIR = [
    "19.12.2026;Nakit Yatirma D8a;;48.296,00;48.296,00",
    "20.12.2026;D8a-1;7.244,40;;41.051,60",
    "21.12.2026;D8a-2;;15.092,50;56.144,10",
    "22.12.2026;D8a-3;1.815,63;;54.328,47",
]


HAREKET = [
    "19.12.2026;H-1;;48.296,00;148.296,00",
    "20.12.2026;H-2;7.244,40;;141.051,60",
    "21.12.2026;H-3;;15.092,50;156.144,10",
    "22.12.2026;H-4;1.815,63;;154.328,47",
]


async def _on(veri: bytes, db: Any = None, org: str | None = None) -> dict[str, Any]:
    d = (await onizle(db, Sahip(org, "u"), [("ekstre.csv", veri)]))["dosyalar"][0]
    return d["onizleme"]


@pytest.mark.anyio
async def test_bekleyen_satir_dosya_toplamina_girmez_ayri_satirda_durur() -> None:
    o = await _on(ekstre(DEVIR))
    assert o["sayilar"]["bekleyen"] == 1
    assert o["dosya_toplamlari"] == [{
        "para": "TRY", "hareket": 3, "giris_kurus": 1_509_250, "cikis_kurus": 906_003, "toplanamayan": 0,
        "bekleyen": {"hareket": 1, "giris_kurus": 4_829_600, "cikis_kurus": 0, "toplanamayan": 0},
    }]


@pytest.mark.asyncio
async def test_hesap_sorusu_bekleyen_satirlar_her_yerde_bekleyen_sayilir(client):
    _, org, uid = await _org(client, "onizleme-tek-kaynak@x.com")
    await _upload(client, org, uid, None, "ilk.csv")
    satirlar = [
        "01.12.2026;E4-1;;13.826,00;82.956,00",
        "01.12.2026;E4-2;3.456,50;;79.499,50",
        "01.12.2026;E4-4;;20.739,00;100.238,50",
    ]
    async with client._maker() as db:
        o = await _on(ekstre(satirlar, iban=IBAN.split(":")[1]), db, org)
    s = o["sayilar"]
    assert (s["okunan"], s["kabul"], s["bekleyen"], s["yeni"], s["hesap_sorusu"]) == (3, 0, 3, 0, 3)
    assert o["dosya_toplamlari"] == [{
        "para": "TRY", "hareket": 0, "giris_kurus": 0, "cikis_kurus": 0, "toplanamayan": 0,
        "bekleyen": {"hareket": 3, "giris_kurus": 3_456_500, "cikis_kurus": 345_650, "toplanamayan": 0},
    }]
    assert o["bakiye_sutunu"]["bekleyen_dahil"]["adet"] == 3        # kontrole katılan bekleyen satırlar adıyla anılır


@pytest.mark.anyio
async def test_bakiye_sutunu_tutuyorsa_acilis_hareket_kapanis_soylenir() -> None:
    b = (await _on(ekstre(HAREKET)))["bakiye_sutunu"]
    assert (b["durum"], b["para"], b["acilis"], b["hareket_toplami"], b["beklenen_kapanis"], b["kapanis"], b["fark"]) == (
        "tutuyor", "TRY", "100000.00", "54328.47", "154328.47", "154328.47", "0.00")


@pytest.mark.anyio
async def test_devir_sorusu_yanitsizken_acilis_ve_hareket_soylenmez() -> None:
    b = (await _on(ekstre(DEVIR)))["bakiye_sutunu"]
    assert (b["durum"], b["acilis"], b["hareket_toplami"], b["beklenen_kapanis"], b["kapanis"]) == (
        "tutuyor", None, None, None, "54328.47")
    assert b["bekleyen_dahil"]["adet"] == 1


def uzun(atlanan: int) -> list[str]:
    """15 günlük giriş, her biri 100,00; `atlanan` günü dosyadan çıkarılır (bakiyeler onu saymaya devam eder)."""
    return [f"{g:02d}.12.2026;U-{g};;100,00;{1000 + g * 100}" + ",00" for g in range(1, 16) if g != atlanan]


@pytest.mark.anyio
async def test_eksik_satirli_ekstrede_fark_ve_ilk_tutmayan_satir_soylenir_yukleme_engellenmez() -> None:
    o = await _on(ekstre(uzun(8)))
    b = o["bakiye_sutunu"]
    assert (b["durum"], b["fark"], b["kapanis"]) == ("tutmuyor", "100.00", "2500.00")
    assert b["satir"] == 12          # başlık 4. satır, hareketler 5'ten; çıkarılan 8. günün yerindeki satır 12.
    assert o["onaylanabilir"] is True


@pytest.mark.anyio
async def test_kisa_dosyada_da_fark_soylenir_ama_yon_toplama_girmez() -> None:
    """Üç satırlık dosyada okuyucu yönleri onaylamaz ve her satır bekler; kontrol dosyanın kendi sütununu karşılaştırır."""
    o = await _on(ekstre([HAREKET[0], HAREKET[1], HAREKET[3]]))
    b = o["bakiye_sutunu"]
    assert (b["durum"], b["fark"], b["satir"]) == ("tutmuyor", "15092.50", 7)
    assert [t["hareket"] for t in o["dosya_toplamlari"]] == [0]          # nothing is summed as accepted
    assert o["dosya_toplamlari"][0]["bekleyen"]["toplanamayan"] == 3


@pytest.mark.anyio
async def test_yeniden_eskiye_sirali_ekstre_de_tutar() -> None:
    b = (await _on(ekstre(HAREKET[::-1])))["bakiye_sutunu"]
    assert (b["durum"], b["acilis"], b["kapanis"]) == ("tutuyor", "100000.00", "154328.47")


@pytest.mark.anyio
async def test_bakiye_sutunu_yoksa_kontrol_edilemedi_denir_rakam_uydurulmaz() -> None:
    satirlar = [s.rsplit(";", 1)[0] for s in HAREKET]
    b = (await _on(ekstre(satirlar, "Tarih;Açıklama;Borç;Alacak")))["bakiye_sutunu"]
    assert b == {"durum": "kontrol_edilemedi", "neden": "bakiye_sutunu_yok"}


def _cumle(**ek: Any) -> str:
    return _generate_deterministic_sentences(
        net_change_cents=0, end_balance_cents=100_000, starting_cash_cents=100_000, approaching_title="GİB",
        approaching_amount_cents=1_993_603, approaching_date="2026-12-28", action_title="", action_detail="",
        action_amount_cents=0, **ek,
    )[1]


def test_pazartesi_cumlesi_tahmini_tutari_tahmini_diye_soyler() -> None:
    assert "tahmini" in _cumle(approaching_estimated=True)
    assert "tahmini" not in _cumle()


# ── inceleme bulguları (24 Aralık) ───────────────────────────────────────────

GIRIS_CIKIS = "Tarih;Açıklama;Giriş;Çıkış;Bakiye"
TERS_TUTMAYAN = [      # yeniden eskiye; 21 Aralık satırı dosyada yok, hiçbir bakiye adımı tutmuyor
    "22.12.2026;H4;;1.815,63;154.328,47",
    "20.12.2026;H2;;7.244,40;141.051,60",
]
SIRASIZ = {"durum": "kontrol_edilemedi", "neden": "sira_belirsiz"}


@pytest.mark.anyio
@pytest.mark.parametrize(("satirlar", "ilk_hatali"), [(TERS_TUTMAYAN, 5), (TERS_TUTMAYAN[::-1], 6)])
async def test_hicbir_adim_tutmasa_da_kapanis_en_yeni_gunun_bakiyesidir(satirlar: list[str], ilk_hatali: int) -> None:
    b = (await _on(ekstre(satirlar, GIRIS_CIKIS)))["bakiye_sutunu"]
    assert (b["durum"], b["acilis"], b["beklenen_kapanis"], b["kapanis"], b["fark"], b["satir"]) == (
        "tutmuyor", "148296.00", "139235.97", "154328.47", "15092.50", ilk_hatali)


@pytest.mark.anyio
async def test_ayni_gunlu_ve_tutmayan_ekstrede_sira_tahmin_edilmez_rakam_yazilmaz() -> None:
    ayni_gun = [s.replace("22.12", "20.12") for s in TERS_TUTMAYAN]
    assert (await _on(ekstre(ayni_gun, GIRIS_CIKIS)))["bakiye_sutunu"] == SIRASIZ


@pytest.mark.anyio
async def test_son_gunun_ic_sirasi_belli_degilse_kapanis_yazilmaz() -> None:
    """Günler yeniden eskiye, ama en yeni günde iki satır var ve bakiyeler hangisinin son olduğunu söylemiyor."""
    satirlar = ["22.12.2026;A;;10,00;900,00", "22.12.2026;B;;20,00;700,00", "20.12.2026;C;;30,00;500,00"]
    assert (await _on(ekstre(satirlar, GIRIS_CIKIS)))["bakiye_sutunu"] == SIRASIZ


@pytest.mark.anyio
async def test_ayni_gunlu_ama_bakiyesi_tutan_ekstrede_sirayi_bakiye_soyler() -> None:
    satirlar = ["20.12.2026;" + s.split(";", 1)[1] for s in HAREKET[::-1]]
    b = (await _on(ekstre(satirlar)))["bakiye_sutunu"]
    assert (b["durum"], b["acilis"], b["kapanis"]) == ("tutuyor", "100000.00", "154328.47")


@pytest.mark.anyio
@pytest.mark.parametrize("devirli", [True, False])
async def test_yonu_bakiyeden_okunan_tablo_kendini_dogrulamaz(devirli: bool) -> None:
    satirlar = [
        "01.03.2026;Devir Bakiye;500.000,00;500.000,00", "03.03.2026;Beta;200.000,00;700.000,00",
        "08.03.2026;Gama;50.000,00;650.000,00", "12.03.2026;Delta;14.818,82;664.818,82",
    ]
    o = await _on(ekstre(satirlar if devirli else satirlar[1:], "Tarih;Açıklama;Tutar;Bakiye"))
    assert o["bakiye_sutunu"] == {"durum": "kontrol_edilemedi", "neden": "yon_bakiyeden"}


@pytest.mark.anyio
async def test_isaretli_tutar_sutunu_bagimsizdir_kontrol_edilir() -> None:
    satirlar = [
        "19.12.2026;H-1;48.296,00;148.296,00", "20.12.2026;H-2;-7.244,40;141.051,60",
        "21.12.2026;H-3;15.092,50;156.144,10", "22.12.2026;H-4;-1.815,63;154.328,47",
    ]
    b = (await _on(ekstre(satirlar, "Tarih;Açıklama;Tutar;Bakiye")))["bakiye_sutunu"]
    assert (b["durum"], b["kapanis"], b["adim"]) == ("tutuyor", "154328.47", {"sayilan": 3, "sayilmayan": 0})


def _satir(gun: int, tutar: int, yon: str, bakiye: int, **ek: Any) -> dict[str, Any]:
    return {"source_index": gun, "transaction_date": f"2026-12-{gun:02d}", "amount_cents": tutar, "type": yon,
            "balance_cents": bakiye, "currency": "TRY", **ek}


def _kontrol(rows: list[dict[str, Any]]) -> dict[str, Any]:
    hazir: Any = SimpleNamespace(mt940=None, tablo=object(), tablolar=1)
    sonuc = bakiye_sutunu(hazir, rows, [], lambda r: r["source_index"])
    assert sonuc is not None
    return sonuc


def test_kismen_bakiyeden_okunan_yonlerde_yalniz_bagimsiz_adimlar_sayilir() -> None:
    turetilmis = {"direction_derived": True}
    rows = [
        _satir(1, 100, "income", 1100), _satir(2, 50, "expense", 1050),
        _satir(3, 70, "income", 1120, **turetilmis), _satir(4, 20, "expense", 1100),
    ]
    b = _kontrol(rows)
    assert (b["durum"], b["adim"], b["kapanis"], b["fark"]) == ("tutuyor", {"sayilan": 2, "sayilmayan": 1}, "11.00", "0.00")
    assert (b["acilis"], b["hareket_toplami"], b["beklenen_kapanis"]) == (None, None, None)

    rows[3]["balance_cents"] = 1095          # bağımsız adım tutmuyor: fark yalnız ondan gelir
    b = _kontrol(rows)
    assert (b["durum"], b["fark"], b["satir"], b["adim"]) == ("tutmuyor", "-0.05", 4, {"sayilan": 2, "sayilmayan": 1})


def test_bagimsiz_satir_hicbir_adimi_sinamiyorsa_kontrol_edilemedi() -> None:
    rows = [_satir(1, 100, "income", 1100), _satir(2, 50, "expense", 1050, direction_derived=True)]
    assert _kontrol(rows) == {"durum": "kontrol_edilemedi", "neden": "yon_bakiyeden"}


@pytest.mark.asyncio
@pytest.mark.parametrize("gecikme", [2, 0])
async def test_pazartesi_metni_tahmini_gunlu_alacagi_soyler_tutari_tahmini_saymaz(
    client, monkeypatch: pytest.MonkeyPatch, gecikme: int,
) -> None:
    _, org, _ = await _org(client, f"onizleme-alacak-{gecikme}@x.com")

    async def gecikmeler(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return [{"counterparty": "Yavaş AŞ", "direction": "receivable", "settled": 3, "average_delay_days": gecikme}]

    monkeypatch.setattr("app.services.cash_radar.payment_behaviour", gecikmeler)
    async with client._maker() as db:
        db.add(OpenItem(org_id=org, direction="receivable", document_id="R1", counterparty="Yavaş AŞ", amount_cents=2_000_000,
                        issue_date=date(2026, 12, 1), due_date=date(2026, 12, 29), description="Proje"))
        await db.commit()
        b = await assemble_monday_briefing(db, org, anchor_date=date(2026, 12, 28))
    assert "tahsil edilmesi bekleniyor" in b.sentence_action
    assert ("tahmini tarihle" in b.sentence_action) is (gecikme > 0)
    assert "tahmini ₺" not in b.sentence_action


@pytest.mark.asyncio
async def test_pazartesi_metni_radardaki_tahmini_vergiyi_tahmini_diye_soyler(client) -> None:
    """Radardaki kalemden cümledeki "tahmini" sözcüğüne giden bağ."""
    _, org, _ = await _org(client, "onizleme-vergi@x.com")
    vergi = {"counterparty": "GİB", "amount_cents": 1_993_603, "expected_date": "2026-12-28", "basis": "estimated"}
    async with client._maker() as db:
        for basis in ("estimated", "known"):
            with pytest.MonkeyPatch.context() as mp:
                mp.setattr("app.services.monday_briefing.compute_cash_radar", _vergili_radar({**vergi, "basis": basis}))
                b = await assemble_monday_briefing(db, org, anchor_date=date(2026, 12, 28))
            assert ("tahmini ₺19.936,03" in b.sentence_obligation) is (basis == "estimated")


def _vergili_radar(kalem: dict[str, Any]) -> Any:
    async def radar(db: Any, org: str, anchor_date: date) -> Any:
        r = await compute_cash_radar(db, org, anchor_date=anchor_date)
        r.weeks[0].payables.append(kalem)
        return r

    return radar


# ── para birimleri toplanmaz ─────────────────────────────────────────────────

def _para_sutunlu(kodlar: list[str]) -> bytes:
    satirlar = [f"{s};{k}" for s, k in zip(HAREKET, kodlar, strict=True)]
    return ("\r\n".join(["Tarih;Açıklama;Borç;Alacak;Bakiye;Para Birimi", *satirlar]) + "\r\n").encode("utf-8-sig")


@pytest.mark.anyio
@pytest.mark.parametrize(("kodlar", "neden"), [
    (["TRY", "TRY", "USD", "TRY"], "birden_cok_para_birimi"),
    (["TRY", "TRY", "", "TRY"], "birden_cok_para_birimi"),              # yazılmamış para birimi TRY sayılmaz
    (["XXX", "QQQ", "XXX", "QQQ"], "para_birimi_okunamadi"),            # ikisi de okunamıyor: aynı para birimi demek değil
])
async def test_farkli_ya_da_okunamayan_para_birimleri_tek_bakiyede_toplanmaz(kodlar: list[str], neden: str) -> None:
    assert (await _on(_para_sutunlu(kodlar)))["bakiye_sutunu"] == {"durum": "kontrol_edilemedi", "neden": neden}


@pytest.mark.anyio
async def test_tek_para_birimli_sutunda_kontrol_yapilir() -> None:
    b = (await _on(_para_sutunlu(["USD"] * 4)))["bakiye_sutunu"]
    assert (b["durum"], b["para"], b["kapanis"]) == ("tutuyor", "USD", "154328.47")


def test_varsayilan_para_birimi_dosyanin_yazdigiyla_toplanmaz() -> None:
    rows = [_satir(1, 100, "income", 1100), _satir(2, 50, "expense", 1050, currency_assumed=True)]
    assert _kontrol(rows) == {"durum": "kontrol_edilemedi", "neden": "birden_cok_para_birimi"}
    b = _kontrol([{**r, "currency_assumed": True} for r in rows])       # hiçbiri yazmıyor: tek (varsayılan) para birimi
    assert (b["durum"], b["para"]) == ("tutuyor", "TRY")
