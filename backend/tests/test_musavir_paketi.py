"""Müşavir aylık paketi: the month-end workbook an accountant asks for, from a seeded company.

The company (`_tohum`) has two proven bank accounts in two currencies, a third account with no statement for the month,
open receivables and payables with a partial payment dated after the month end, cheques and notes, a row held at
import, a possible duplicate, and a counterparty named like a formula. October 2026 is complete on the pinned clock
(2026-11-25); August 2026 holds nothing at all.
"""
from __future__ import annotations

import io
import zipfile
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
import pytest_asyncio
from openpyxl import load_workbook
from sqlalchemy import select

from app.core import clock
from app.middleware.audit import AuditLogMiddleware
from app.models.canonical_transaction import CanonicalTransaction
from app.models.held_transaction import HeldTransaction
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.models.organization import Organization
from app.services.musavir_paketi import excel
from app.services.musavir_paketi.modeller import MAX_BANKA_SATIRI
from tests.api_helpers import arka_plan_bitsin, bellek_istemcisi
from tests.radar_helpers import statement_meta, upload
from tests.test_route_authorisation import _company

URL = "/api/v1/musavir-paketi"
AY = "2026-10"
FORMUL = "=HYPERLINK(\"http://kotu.example\",\"tikla\")"
ROLLER = ("viewer", "analyst", "cfo", "admin", "owner", "smmm")


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def _satir(gun: str, tutar: int, tur: str, **ek: Any) -> dict[str, Any]:
    return {"transaction_date": gun, "amount_cents": tutar, "type": tur, "category": "other_expense", **ek}


async def _kalem(db, org_id: str, **alan: Any) -> OpenItem:
    ana = {"org_id": org_id, "instrument": "invoice", "paid_cents": 0, "status": "open", "currency": "TRY"}
    item = OpenItem(**{**ana, **alan})
    db.add(item)
    await db.flush()
    return item


async def _tohum(client, org_id: str) -> None:
    async with client._maker() as db:
        org = await db.get(Organization, org_id)
        org.name, org.vkn = "Yıldız Tekstil", "1234567890"
        await db.commit()
    ekstre_a = statement_meta("2026-10-01", "2026-10-31", 1000_00, 1300_00, identity="iban:TR000000000000000000001111",
                              points={"2026-10-05": 1500_00, "2026-10-20": 1300_00})
    ekstre_b = statement_meta("2026-10-01", "2026-10-31", 1000_00, 700_00, currency="USD", identity="iban:TR000000000000000000002222",
                              points={"2026-10-10": 700_00})
    ekstre_c = statement_meta("2026-09-01", "2026-09-30", 500_00, 500_00, currency="EUR", identity="iban:TR000000000000000000003333",
                              points={"2026-09-15": 500_00})
    await upload(client, org_id, _satir("2026-10-05", 500_00, "income", description="Tahsilat", counterparty="Alfa Ltd"),
                 _satir("2026-10-20", 200_00, "expense", description="Kira", counterparty="Mal Sahibi"),
                 meta=ekstre_a, filename="ana-hesap.csv")
    await upload(client, org_id, _satir("2026-10-10", 300_00, "expense", currency="USD", description="Yazılım", counterparty="Bulut Inc"),
                 meta=ekstre_b, filename="dolar-hesap.csv")
    await upload(client, org_id, _satir("2026-09-15", 10_00, "expense", currency="EUR", description="Eylül"),
                 meta=ekstre_c, filename="euro-hesap.csv")
    async with client._maker() as db:
        db.add(CanonicalTransaction(
            org_id=org_id, source_type="manual", source_record_id="elle-1", transaction_date=datetime(2026, 10, 15, tzinfo=UTC),
            amount_cents=40_00, currency="TRY", direction="expense", counterparty=FORMUL, description="+1 not", basis="cash"))
        db.add(CanonicalTransaction(
            org_id=org_id, source_type="manual", source_record_id="elle-2", transaction_date=datetime(2026, 10, 16, tzinfo=UTC),
            amount_cents=99_00, currency="TRY", direction="expense", basis="cash", ledger_status="possible_duplicate"))
        alacak = await _kalem(db, org_id, direction="receivable", document_id="F-1", counterparty="Alfa Ltd", amount_cents=1000_00,
                              paid_cents=400_00, issue_date=date(2026, 10, 2), due_date=date(2026, 10, 20))
        for tutar, gun, sayac in ((300_00, date(2026, 10, 25), 1), (100_00, date(2026, 11, 5), 2)):
            db.add(OpenItemMatch(org_id=org_id, open_item_id=alacak.id, ledger_row_id=f"satir-{sayac}", amount_cents=tutar,
                                 method="auto", status="confirmed", matched_on=gun))
        await _kalem(db, org_id, direction="receivable", document_id="F-2", counterparty="Beta Inc", amount_cents=500_00,
                     currency="USD", issue_date=date(2026, 10, 3), due_date=date(2026, 11, 15))
        await _kalem(db, org_id, direction="payable", document_id="F-3", counterparty="Gama AŞ", amount_cents=250_00,
                     issue_date=date(2026, 8, 1), due_date=date(2026, 9, 1))
        await _kalem(db, org_id, direction="payable", document_id="F-4", counterparty="Delta", amount_cents=80_00,
                     issue_date=date(2026, 10, 9), due_date=None, payment_note="%50 peşin, %50 45 gün sonra")
        await _kalem(db, org_id, direction="payable", instrument="cheque", document_id="cek:1", counterparty="Epsilon",
                     description="X Bank 0012", amount_cents=2000_00, currency="USD", issue_date=date(2026, 10, 1), due_date=date(2026, 11, 10))
        await _kalem(db, org_id, direction="receivable", instrument="promissory_note", document_id="senet-9", counterparty="Zeta",
                     amount_cents=700_00, issue_date=date(2026, 9, 1), due_date=date(2026, 10, 15))
        job_id = (await db.execute(select(CanonicalTransaction.source_job_id).where(CanonicalTransaction.source_job_id.is_not(None)).limit(1))).scalar_one()
        db.add(HeldTransaction(job_id=job_id, org_id=org_id, row_key="k1", status="pending", payload={
            "transaction_date": "2026-10-12", "amount_cents": 50_00, "currency": None, "type": "expense", "description": "Belirsiz kalem",
            "hold_reasons": ["currency_unknown"]}))
        await db.commit()


async def _paket_al(client, basliklar: dict[str, str], ay: str = AY) -> dict[str, list[list[Any]]]:
    res = await client.post(f"{URL}/indir", headers=basliklar, json={"ay": ay})
    assert res.status_code == 200, res.text
    wb = load_workbook(io.BytesIO(res.content))
    return {ws.title: [[c.value for c in row] for row in ws.iter_rows(min_row=7)] for ws in wb.worksheets}


def _bul(sayfa: list[list[Any]], *parca: str) -> list[Any]:
    for r in sayfa:
        if all(p in " | ".join(str(c) for c in r if c is not None) for p in parca):
            return r
    raise AssertionError(f"{parca} yok: {sayfa}")


@pytest_asyncio.fixture
async def sirket(client):
    org_id, roller = await _company(client, "paket-a", roles=ROLLER)
    await _tohum(client, org_id)
    return org_id, roller


async def test_every_sheet_says_what_it_holds(client, sirket):
    _, roller = sirket
    sayfalar = await _paket_al(client, roller["owner"])
    assert list(sayfalar) == ["Kapak", "Eksikler ve sorular", "Banka özeti", "Banka hareketleri", "Yaşlandırma özeti",
                              "Açık alacaklar", "Açık borçlar", "Çek-senet", "Vergi takvimi"]
    kapak = {r[0]: r[1] for r in sayfalar["Kapak"] if r[0]}
    assert kapak["Şirket"] == "Yıldız Tekstil" and kapak["Vergi kimlik no"] == "1234567890"
    assert kapak["Dönem"] == "Ekim 2026 (01.10.2026 - 31.10.2026)" and "İstanbul saati" in kapak["Hazırlandığı an"]
    assert kapak["Önemli"].endswith("beyanname değildir ve vergi hesabı yerine geçmez.")
    assert any(k.startswith("Veri güncelliği") for k in kapak)


async def test_bank_sheets_are_per_account_and_currency_with_proven_balances(client, sirket):
    _, roller = sirket
    sayfalar = await _paket_al(client, roller["owner"])
    ozet = sayfalar["Banka özeti"]
    ana = _bul(ozet, "ana-hesap.csv", "****1111")
    # opening 1.000,00, in 500,00, out 200,00, closing 1.300,00 - and the sheet says the figures agree
    assert ana[1] == "TRY" and ana[3] == 1000 and ana[4] == 500 and ana[5] == 200 and ana[6] == 1300 and ana[7].startswith("Tutuyor")
    dolar = _bul(ozet, "dolar-hesap.csv")
    assert dolar[1] == "USD" and dolar[3] == 1000 and dolar[6] == 700
    assert not any("euro-hesap.csv" in str(r) for r in ozet)  # September only: nothing is claimed for October (see the missing list)
    belirsiz = _bul(ozet, "Hesap belirlenemedi")
    assert belirsiz[3] == "bilinmiyor" and belirsiz[6] == "bilinmiyor"  # no proven statement: balances are "bilinmiyor", not zero
    hareket = sayfalar["Banka hareketleri"]
    assert not any(r[7] == "Eşleşti" for r in hareket if r[0])
    assert len([r for r in hareket if r[0]]) == 4  # 2 + 1 + the unassigned one; the possible duplicate is not listed
    assert not any(r[5] == 99 or r[6] == 99 for r in hareket if r[0])
    # amounts never added across currencies: every summary row names its one currency
    assert all(r[1] for r in ozet if r[0] and not str(r[0]).startswith("Dayanak"))


async def test_open_items_as_of_month_end_age_per_currency(client, sirket):
    _, roller = sirket
    sayfalar = await _paket_al(client, roller["owner"])
    alacaklar = sayfalar["Açık alacaklar"]
    f1 = _bul(alacaklar, "F-1")
    # 1.000,00 less the 300,00 confirmed on 25 Oct; the 100,00 of 5 Nov and the 400,00 counter on the item do not count
    assert f1[5] == 1000 and f1[6] == 300 and f1[7] == 700 and f1[8] == 11 and f1[9] == "1-30 gün gecikmiş"
    assert _bul(alacaklar, "F-2")[9] == "Vadesi gelmemiş" and _bul(alacaklar, "F-2")[4] == "USD"
    borclar = sayfalar["Açık borçlar"]
    assert _bul(borclar, "F-3")[9] == "31-60 gün gecikmiş" and _bul(borclar, "F-4")[9] == "Vade tarihi yok"
    assert not any("cek:1" in str(r) for r in alacaklar + borclar)  # cheques have their own sheet
    yas = sayfalar["Yaşlandırma özeti"]
    assert _bul(yas, "Alacak", "TRY", "Toplam")[4] == 700 and _bul(yas, "Alacak", "USD", "Toplam")[4] == 500
    assert not any(r[1] in (None, "") for r in yas if r[0])


async def test_cheques_and_notes_with_status_and_source(client, sirket):
    _, roller = sirket
    cek = (await _paket_al(client, roller["owner"]))["Çek-senet"]
    verilen = _bul(cek, "Verilen", "Epsilon")
    assert verilen[0] == "Çek" and verilen[4] == "USD" and verilen[8] == "Açık, vadesi gelmemiş" and verilen[10] == "Sahibin beyanı"
    alinan = _bul(cek, "Alınan", "Zeta")
    assert alinan[0] == "Senet" and alinan[8].startswith("Açık, vadesi geçmiş") and alinan[10] == "Belgeden"
    assert any("Verilen açık çek/senet: 1 adet" in str(r[0]) for r in cek)


async def test_tax_calendar_carries_each_rules_source_and_states_no_amount(client, sirket):
    _, roller = sirket
    takvim = (await _paket_al(client, roller["owner"]))["Vergi takvimi"]
    satirlar = [r for r in takvim if r[1]]
    assert satirlar and all(r[2] == "hesaplanmadı" and r[3] in ("Evet", "Hayır") and r[5] and r[7] for r in satirlar)
    assert all(date(2026, 10, 1) <= r[0].date() <= date(2026, 11, 30) for r in satirlar)


async def test_company_without_the_turkey_pack_gets_no_statutory_calendar(client):
    org_id, roller = await _company(client, "paket-yok", roles=("owner",))
    async with client._maker() as db:
        (await db.get(Organization, org_id)).regional_packs = []
        await db.commit()
    takvim = (await _paket_al(client, roller["owner"]))["Vergi takvimi"]
    assert "etkin değil" in str(takvim[0][0]) and len(takvim) == 1


async def test_missing_list_names_what_could_not_be_determined(client, sirket):
    _, roller = sirket
    res = await client.get(f"{URL}/onizleme", headers=roller["owner"], params={"ay": AY})
    assert res.status_code == 200
    eksikler = res.json()["data"]["eksikler"]
    basliklar = " | ".join(e["baslik"] for e in eksikler)
    for beklenen in ("bu ay için ekstre yok", "Olası tekrar", "Hangi hesaba ait olduğu belirlenemeyen hareket",
                     "Faturayla eşleşmeyen banka hareketi", "Para birimi belirlenemeyen kayıt", "İçeri alınırken bekletilen satır",
                     "Vade tarihi olmayan açık borç", "Vadesi geçmiş, banka karşılığı bulunamayan çek/senet", "Vergi tutarları hesaplanmadı"):
        assert beklenen in basliklar, beklenen
    eksik_sayfa = (await _paket_al(client, roller["owner"]))["Eksikler ve sorular"]
    assert len([r for r in eksik_sayfa if r[0]]) == len(eksikler)
    assert all(r[7] or r[3] for r in eksik_sayfa if r[0])  # every line has its question or its explanation


async def test_preview_counts_match_the_workbook(client, sirket):
    _, roller = sirket
    onizleme = (await client.get(f"{URL}/onizleme", headers=roller["owner"], params={"ay": AY})).json()["data"]
    sayfalar = await _paket_al(client, roller["owner"])
    assert [s["ad"] for s in onizleme["sayfalar"]] == list(sayfalar)[1:]
    for s in onizleme["sayfalar"]:
        tablo = []
        for satir in sayfalar[s["ad"]]:
            if all(c is None for c in satir):
                break  # the table ends at the first blank row; notes follow it
            tablo.append(satir)
        assert len(tablo) == max(s["satir_sayisi"], 1), s["ad"]
        assert s["bos"] is (s["satir_sayisi"] == 0) and (s["bos_mesaj"] is None) is (not s["bos"])
    assert onizleme["sabit_cumle"].startswith("Bu çalışma kitabındaki rakamlar") and onizleme["sirket"] == "Yıldız Tekstil"


async def test_an_empty_month_is_stated_not_zeroed(client):
    _, roller = await _company(client, "paket-bos", roles=("owner",))
    sayfalar = await _paket_al(client, roller["owner"], "2026-08")
    assert "banka hareketi yok" in str(sayfalar["Banka hareketleri"][0][0])
    assert "açık alacak kalemi yok" in str(sayfalar["Açık alacaklar"][0][0])
    assert len([r for r in sayfalar["Banka özeti"] if r[0]]) == 1  # only the "no account" sentence, no zero rows
    eksik = " ".join(str(c) for r in sayfalar["Eksikler ve sorular"] for c in r)
    assert "için banka verisi yok" in eksik
    assert not any(isinstance(c, (int, float)) and c == 0 for r in sayfalar["Banka özeti"] for c in r)


async def test_a_month_that_is_not_over_says_so(client, sirket):
    _, roller = sirket
    res = await client.get(f"{URL}/onizleme", headers=roller["owner"], params={"ay": "2026-11"})
    assert "Ay henüz bitmedi" in " ".join(e["baslik"] for e in res.json()["data"]["eksikler"])
    gelecek = await client.get(f"{URL}/onizleme", headers=roller["owner"], params={"ay": "2027-01"})
    assert gelecek.status_code == 422 and "başlamamış" in gelecek.json()["error"]
    kotu = await client.get(f"{URL}/onizleme", headers=roller["owner"], params={"ay": "2026-13"})
    assert kotu.status_code == 422


async def test_formula_looking_text_is_written_as_text(client, sirket):
    _, roller = sirket
    res = await client.post(f"{URL}/indir", headers=roller["owner"], json={"ay": AY})
    wb = load_workbook(io.BytesIO(res.content))
    bulundu = False
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                assert c.data_type != "f", (ws.title, c.coordinate)
                if isinstance(c.value, str) and c.value.startswith(("=", "+", "-", "@")):
                    assert c.data_type == "s", (ws.title, c.coordinate, c.value)
                    assert c.quotePrefix, (ws.title, c.coordinate, c.value)
                    bulundu = bulundu or c.value == FORMUL
    assert bulundu


async def test_cell_text_is_never_evaluated_for_any_leading_character():
    from app.services.musavir_paketi.modeller import METIN, Kolon, Paket, Sayfa

    degerler = ["=1+1", "+5", "-5", "@SUM(A1)", "\t=x", "normal", "a\x00b"]
    s = Sayfa(ad="T", baslik="b", dayanak="d", tarih_araligi="t", kolonlar=[Kolon("K", METIN)], satirlar=[[v] for v in degerler])
    veri = excel.yaz(Paket(ay=AY, kapak={}, sayfalar=[s], eksikler=[], olusturuldu=clock.now()))
    ws = load_workbook(io.BytesIO(veri))["T"]
    okunan = [ws.cell(row=7 + i, column=1) for i in range(len(degerler))]
    assert all(c.data_type == "s" for c in okunan)
    assert [c.value for c in okunan][-1] == "ab" and okunan[0].quotePrefix and not okunan[5].quotePrefix


async def test_same_package_same_bytes_under_the_pinned_clock(client, sirket):
    _, roller = sirket
    with clock.pinned(clock.TEST_INSTANT, tick=False):
        bir = await client.post(f"{URL}/indir", headers=roller["owner"], json={"ay": AY})
        iki = await client.post(f"{URL}/indir", headers=roller["owner"], json={"ay": AY})
    assert bir.status_code == iki.status_code == 200 and bir.content == iki.content
    assert "filename*=UTF-8''musavir-paketi-" in bir.headers["content-disposition"]
    assert bir.headers["content-type"].startswith("application/vnd.openxmlformats")


@pytest.mark.parametrize(("rol", "izinli"), [(r, r in {"owner", "admin", "cfo", "smmm"}) for r in ROLLER])
async def test_who_may_generate(client, sirket, rol, izinli):
    _, roller = sirket
    hedef = 200 if izinli else 403
    assert (await client.get(f"{URL}/onizleme", headers=roller[rol], params={"ay": AY})).status_code == hedef
    assert (await client.post(f"{URL}/indir", headers=roller[rol], json={"ay": AY})).status_code == hedef


async def test_no_login_no_package(client, sirket):
    assert (await client.get(f"{URL}/onizleme", params={"ay": AY})).status_code == 401
    assert (await client.post(f"{URL}/indir", json={"ay": AY})).status_code == 401


async def test_an_accountant_gets_only_the_company_she_acts_in(client, sirket):
    org_b, uyeler = await _company(client, "paket-b", roles=("smmm",))
    async with client._maker() as db:
        (await db.get(Organization, org_b)).name = "Başka Şirket"
        await db.commit()
    sayfalar = await _paket_al(client, uyeler["smmm"])
    kapak = {r[0]: r[1] for r in sayfalar["Kapak"] if r[0]}
    assert kapak["Şirket"] == "Başka Şirket"
    assert not any("ana-hesap.csv" in str(r) for r in sayfalar["Banka özeti"])
    assert "(smmm)" in kapak["Hazırlayan"]


async def test_every_download_is_in_the_audit_log(client, sirket, monkeypatch):
    """The audit middleware records each POST (who, when, which month); its writer is captured, the test database is not its own."""
    _, roller = sirket
    yazilan: list[dict[str, Any]] = []

    async def yakala(veri: dict[str, Any]) -> None:
        yazilan.append(veri)

    monkeypatch.setattr(AuditLogMiddleware, "_write_audit", staticmethod(yakala))
    res = await client.post(f"{URL}/indir", headers=roller["owner"], json={"ay": AY})
    await arka_plan_bitsin()
    assert res.status_code == 200 and len(yazilan) == 1
    kayit = yazilan[0]
    assert kayit["action"] == f"POST {URL}/indir" and kayit["request_body"] == {"ay": AY} and kayit["response_status"] == 200
    assert kayit["user_email"] == "u-owner@paket-a.com" and kayit["created_at"] is not None


async def test_a_month_too_large_is_refused_with_a_clear_message(client, sirket, monkeypatch):
    _, roller = sirket
    monkeypatch.setattr("app.services.musavir_paketi.banka.MAX_BANKA_SATIRI", 2)
    res = await client.get(f"{URL}/onizleme", headers=roller["owner"], params={"ay": AY})
    assert res.status_code == 413 and "hazırlanamaz" in res.json()["error"]
    assert MAX_BANKA_SATIRI == 20_000
    monkeypatch.setattr("app.services.musavir_paketi.banka.MAX_BANKA_SATIRI", MAX_BANKA_SATIRI)
    monkeypatch.setattr("app.services.musavir_paketi.kalemler.MAX_KALEM_SATIRI", 1)
    assert (await client.post(f"{URL}/indir", headers=roller["owner"], json={"ay": AY})).status_code == 413


def test_a_balance_is_only_stated_where_a_proven_statement_reaches_the_day():
    from app.services.musavir_paketi.banka import Hesap, _kontrol, kapanis_bakiyesi

    hesap = Hesap("h", {"j"}, False, gunluk={"2026-10-05": 150_000, "2026-10-20": 130_000},
                  kapsam=[{"start": "2026-10-01", "end": "2026-10-28", "opening_cents": 100_000}])
    assert kapanis_bakiyesi(hesap, date(2026, 9, 30)) == 100_000   # the statement opens on 1 Oct: its opening balance
    assert kapanis_bakiyesi(hesap, date(2026, 10, 25)) == 130_000  # inside the span: the last stated day
    assert kapanis_bakiyesi(hesap, date(2026, 10, 31)) is None     # the statement stops on the 28th: nothing is claimed
    assert kapanis_bakiyesi(hesap, date(2026, 8, 31)) is None
    assert _kontrol(100_000, 130_000, 50_000, 20_000) == ("Tutuyor: ay başı bakiye + girişler - çıkışlar = ay sonu bakiye.", 0)
    metin, fark = _kontrol(100_000, 130_000, 50_000, 10_000)
    assert fark == -10_000 and metin.startswith("Tutmuyor: fark -100,00")
    assert _kontrol(None, 130_000, 0, 0)[1] is None


async def _tum_sayfalar(client, basliklar: dict[str, str], ay: str = AY):
    res = await client.post(f"{URL}/indir", headers=basliklar, json={"ay": ay})
    assert res.status_code == 200, res.text
    return load_workbook(io.BytesIO(res.content))


async def test_counts_amounts_and_dates_are_numbers_and_dates_never_text(client, sirket):
    """Every amount, count and date cell holds a real number or date (a text '2' cannot be summed or sorted)."""
    _, roller = sirket
    wb = await _tum_sayfalar(client, roller["owner"])
    sayilar = {"Hareket sayısı", "Kalem sayısı", "Gecikme (gün)", "No", "Sayı"}
    kontrol = 0
    for ws in wb.worksheets:
        basliklar = {c.column: c.value for c in ws[6] if c.value}
        for satir in ws.iter_rows(min_row=7):
            for c in satir:
                if c.value in (None, "", "bilinmiyor"):
                    continue
                if basliklar.get(c.column) in sayilar:
                    assert isinstance(c.value, int), (ws.title, c.coordinate, c.value)
                    kontrol += 1
                if c.number_format == "#,##0.00":
                    assert isinstance(c.value, (int, float, Decimal)), (ws.title, c.coordinate, c.value)
                    kontrol += 1
                if c.number_format == "DD.MM.YYYY":
                    assert isinstance(c.value, (date, datetime)), (ws.title, c.coordinate, c.value)
                    kontrol += 1
    assert kontrol > 30


async def test_no_number_is_wider_than_its_column(client, sirket):
    """A number that does not fit its column shows as ####: every amount and date fits the width the sheet gives it."""
    _, roller = sirket
    for ws in (await _tum_sayfalar(client, roller["owner"])).worksheets:
        for satir in ws.iter_rows(min_row=7):
            for c in satir:
                if c.number_format == "#,##0.00" and isinstance(c.value, (int, float, Decimal)):
                    assert len(f"{c.value:,.2f}") + 1 <= ws.column_dimensions[c.column_letter].width, (ws.title, c.coordinate)
                if c.number_format == "DD.MM.YYYY" and c.value is not None:
                    assert ws.column_dimensions[c.column_letter].width >= 11, (ws.title, c.coordinate)


async def test_a_wide_amount_widens_its_column():
    from app.services.musavir_paketi.modeller import PARA, Kolon, Paket, Sayfa

    s = Sayfa(ad="G", baslik="b", dayanak="d", tarih_araligi="t", kolonlar=[Kolon("Tutar", PARA, 10)], satirlar=[[123_456_789_012_345]])
    ws = load_workbook(io.BytesIO(excel.yaz(Paket(ay=AY, kapak={}, sayfalar=[s], eksikler=[], olusturuldu=clock.now()))))["G"]
    assert ws.column_dimensions["A"].width >= len("1.234.567.890.123,45") + 1   # the grouped, comma-decimal figure fits
    assert float(ws["A7"].value) == 1234567890123.45


async def test_long_text_wraps_and_the_title_lines_span_the_table(client, sirket):
    _, roller = sirket
    wb = await _tum_sayfalar(client, roller["owner"])
    eksik = wb["Eksikler ve sorular"]
    assert eksik["D7"].alignment.wrap_text is True   # the long explanation column wraps, nothing is cut at the cell edge
    assert any(str(r).startswith("A1:") for r in eksik.merged_cells.ranges)  # the title line spans the whole table
    assert wb["Yaşlandırma özeti"].row_dimensions[2].height > 15   # the long "Dayanak" sentence has the height it needs


async def test_hostile_user_text_is_neutralised_everywhere_it_can_land(client, sirket):
    """A description or name that starts like a formula (including the classic DDE one) is only ever text, in every sheet."""
    org_id, roller = sirket
    dde = "=cmd|' /C calc'!A0"
    async with client._maker() as db:
        db.add(CanonicalTransaction(
            org_id=org_id, source_type="manual", source_record_id="kotu-1", transaction_date=datetime(2026, 10, 17, tzinfo=UTC),
            amount_cents=10_00, currency="TRY", direction="expense", counterparty="@SUM(1+1)", description=dde, basis="cash"))
        await _kalem(db, org_id, direction="payable", document_id="-2+3", counterparty="+HYPERLINK(\"x\")", amount_cents=70_00,
                     issue_date=date(2026, 10, 4), due_date=date(2026, 11, 4), payment_note=dde)
        job_id = (await db.execute(select(CanonicalTransaction.source_job_id).where(CanonicalTransaction.source_job_id.is_not(None)).limit(1))).scalar_one()
        db.add(HeldTransaction(job_id=job_id, org_id=org_id, row_key="kotu-2", status="pending", payload={
            "transaction_date": "2026-10-12", "amount_cents": 50_00, "currency": None, "type": "expense", "description": dde,
            "hold_reasons": ["currency_unknown"]}))
        await db.commit()
    res = await client.post(f"{URL}/indir", headers=roller["owner"], json={"ay": AY})
    with zipfile.ZipFile(io.BytesIO(res.content)) as z:
        assert not any(b"<f>" in z.read(n) or b"<f " in z.read(n) for n in z.namelist() if n.startswith("xl/worksheets/"))
    wb = load_workbook(io.BytesIO(res.content))
    bulunan = {dde: 0, "@SUM(1+1)": 0, "-2+3": 0}
    for ws in wb.worksheets:
        for satir in ws.iter_rows():
            for c in satir:
                if isinstance(c.value, str) and c.value.startswith(("=", "+", "-", "@")):
                    assert c.data_type == "s", (ws.title, c.coordinate, c.value)
                    assert c.quotePrefix, (ws.title, c.coordinate, c.value)
                    for k in bulunan:
                        bulunan[k] += k in c.value
    assert all(bulunan.values()), bulunan   # each hostile text really landed in a cell, as text


async def test_every_empty_sheet_says_why_it_is_empty(client):
    _, roller = await _company(client, "paket-bos2", roles=("owner",))
    wb = await _tum_sayfalar(client, roller["owner"], "2026-08")
    for ws in wb.worksheets:
        if ws.title in ("Kapak", "Eksikler ve sorular", "Vergi takvimi"):  # the calendar has the next month's statutory dates even here
            continue
        neden = ws["A7"].value
        assert isinstance(neden, str), ws.title
        assert len(neden) > 25, ws.title   # the reason is a sentence, not a blank sheet
        assert ws["A8"].value is None, ws.title


async def test_a_month_not_over_is_read_as_of_today_not_as_of_its_last_day(client, sirket):
    """On 25 Nov (pinned), a due date of 28 Nov has not passed: it is neither "gecikmiş" nor "vadesi geçmiş"."""
    org_id, roller = sirket
    async with client._maker() as db:
        await _kalem(db, org_id, direction="receivable", document_id="F-AY", counterparty="Sonra Ltd", amount_cents=100_00,
                     issue_date=date(2026, 11, 10), due_date=date(2026, 11, 28))
        await _kalem(db, org_id, direction="payable", instrument="cheque", document_id="cek:ay", counterparty="Vade Önde",
                     amount_cents=300_00, issue_date=date(2026, 11, 12), due_date=date(2026, 11, 28))
        await _kalem(db, org_id, direction="receivable", document_id="F-GEC", counterparty="Geçti Ltd", amount_cents=50_00,
                     issue_date=date(2026, 10, 1), due_date=date(2026, 11, 20))
        await db.commit()
    sayfalar = await _paket_al(client, roller["owner"], "2026-11")
    alacaklar = sayfalar["Açık alacaklar"]
    assert _bul(alacaklar, "F-AY")[9] == "Vadesi gelmemiş"
    assert _bul(alacaklar, "F-AY")[8] == 0
    assert _bul(alacaklar, "F-GEC")[9] == "1-30 gün gecikmiş"
    assert _bul(alacaklar, "F-GEC")[8] == 5   # 20 → 25 Nov, not → 30 Nov
    assert _bul(sayfalar["Çek-senet"], "Vade Önde")[8] == "Açık, vadesi gelmemiş"
    aralik = (await _tum_sayfalar(client, roller["owner"], "2026-11"))["Yaşlandırma özeti"]["A3"].value
    assert aralik == "Tarih aralığı: 01.11.2026 - 30.11.2026 (durum 25.11.2026 itibarıyla; ay henüz bitmedi)"
