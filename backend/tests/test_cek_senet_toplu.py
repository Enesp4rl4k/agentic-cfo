"""Çek ve senetlerin toplu girişi: yapıştır ya da dosya yükle, satır durumu, tek işlemde yazma, roller, şablon.

A row is read and checked without writing anything; the ticked ones are written through the same function single
entry uses, all or none, leaving the same record. Currency is never assumed, a formula is never evaluated.
"""
from __future__ import annotations

import io
from datetime import datetime

import pytest
import pytest_asyncio
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select

from app.models.decision import Decision
from app.models.open_item import OpenItem
from app.services import cek_senet_bulk
from app.services.cek_senet import EntryRefused
from app.services.cek_senet_bulk import BulkRefused, parse_amount, parse_due
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_receivable_chase import _member

P = "/api/v1/cek-senet"
PREVIEW = f"{P}/toplu/onizleme"
FILE_PREVIEW = f"{P}/toplu/onizleme/dosya"
WRITE = f"{P}/toplu"
TEMPLATE = f"{P}/toplu/sablon"
HEADER = "Tür\tYön\tKarşı taraf\tTutar\tPara birimi\tVade\tBanka / keşideci\tNumara"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def paste(*rows: str) -> dict:
    return {"text": "\n".join([HEADER, *rows])}


GOOD = [
    "çek\tverdiğimiz\tAcme Ltd\t12.500,75\tEUR\t31.12.2030\tAkbank\t0012345",
    "Senet\tAldığımız\tBeta AŞ\t1250,5\tUSD\t2030-06-15\t\t",
    "ÇEK\tverdigimiz\tGamma AŞ\t300\tGBP\t01/07/2031\tYapı Kredi\tA-77",
]


async def _count(client, model=OpenItem) -> int:
    async with client._maker() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def _rows(client, headers, *lines: str) -> list[dict]:
    res = await client.post(PREVIEW, headers=headers, json=paste(*lines))
    assert res.status_code == 200, res.text
    return res.json()["data"]["rows"]


def _write_body(rows: list[dict], **allow) -> dict:
    return {"rows": [{"row_no": r["row_no"], **r["fields"], "allow_duplicate": allow.get(str(r["row_no"]), False)} for r in rows]}


async def test_happy_path_reads_turkish_formats_and_writes_through_single_entry(client):
    owner, _org_id, _ = await kullanici(client, "toplu-sahip@example.com")
    rows = await _rows(client, owner, *GOOD)
    assert [r["status"] for r in rows] == ["ok", "ok", "ok"] and all(r["selected"] for r in rows)
    assert [r["row_no"] for r in rows] == [2, 3, 4]
    assert [(r["entry"]["instrument"], r["entry"]["direction"], r["entry"]["amount"], r["entry"]["currency"], r["entry"]["due"])
            for r in rows] == [
        ("cheque", "payable", 12_500_75, "EUR", "2030-12-31"),
        ("promissory_note", "receivable", 1_250_50, "USD", "2030-06-15"),
        ("cheque", "payable", 300_00, "GBP", "2031-07-01"),
    ]
    assert await _count(client) == 0   # the preview wrote nothing

    res = await client.post(WRITE, headers=owner, json=_write_body(rows))
    assert res.status_code == 200 and res.json()["data"]["count"] == 3
    async with client._maker() as db:
        items = (await db.execute(select(OpenItem).order_by(OpenItem.amount_cents))).scalars().all()
        decisions = (await db.execute(select(Decision).where(Decision.target_type == "cek_senet"))).scalars().all()
    assert [(i.counterparty, i.amount_cents, i.currency, i.instrument, i.direction, i.status) for i in items] == [
        ("Gamma AŞ", 300_00, "GBP", "cheque", "payable", "open"),
        ("Beta AŞ", 1_250_50, "USD", "promissory_note", "receivable", "open"),
        ("Acme Ltd", 12_500_75, "EUR", "cheque", "payable", "open"),
    ]
    assert items[2].description == "Banka: Akbank · No: 0012345" and items[1].description is None
    # The same record single entry leaves: one owner statement "entered" per item, the owner's word.
    assert sorted(d.target_id for d in decisions) == sorted(i.id for i in items)
    assert {(d.kind, d.outcome, d.decided_via) for d in decisions} == {("owner_statement", "entered", "human")}
    assert all(d.after["verification"] == "owner_stated" for d in decisions)
    # And the list the single-entry screen reads shows them.
    listed = (await client.get(P, headers=owner)).json()["data"]["items"]
    assert len(listed) == 3


async def test_mixed_rows_say_what_is_wrong_and_no_message_names_a_currency(client):
    owner, _, _ = await kullanici(client, "toplu-karisik@example.com")
    rows = await _rows(
        client, owner,
        GOOD[0],
        "çek\tverdiğimiz\tEksik AŞ\t100\t\t31.12.2030\t\t",                    # no currency: not defaulted
        "çek\tverdiğimiz\t\t100\tEUR\t\t\t",                                    # no counterparty, no due day
        "kambiyo\tverdiğimiz\tTür AŞ\t100\tEUR\t31.12.2030\t\t",                # unknown type
        "çek\tgiden\tYön AŞ\t100\tEUR\t31.12.2030\t\t",                         # unknown direction
        "çek\tverdiğimiz\tTutar AŞ\t12x\tEUR\t31.12.2030\t\t",                  # not a number
        "çek\tverdiğimiz\tTutar2 AŞ\t100 TL\tEUR\t31.12.2030\t\t",              # a currency written in the amount
        "çek\tverdiğimiz\tBinlik AŞ\t1,250\tEUR\t31.12.2030\t\t",               # could be read two ways: refused
        "çek\tverdiğimiz\tKuruş AŞ\t10,555\tEUR\t31.12.2030\t\t",               # a fraction of a kuruş
        "çek\tverdiğimiz\tSıfır AŞ\t0\tEUR\t31.12.2030\t\t",
        "çek\tverdiğimiz\tTarih AŞ\t100\tEUR\t31.02.2030\t\t",                  # no such day
        "çek\tverdiğimiz\tBirim AŞ\t100\t€\t31.12.2030\t\t",                    # a symbol, not a three-letter code
    )
    by_name = {r["fields"]["counterparty"]: r for r in rows}
    assert rows[0]["status"] == "ok"
    assert by_name["Eksik AŞ"]["status"] == "missing" and "para birimi" in by_name["Eksik AŞ"]["messages"][0]
    assert by_name[""]["status"] == "missing" and by_name[""]["messages"][0] == "Eksik alan: karşı taraf, vade."
    for name in ("Tür AŞ", "Yön AŞ", "Tutar AŞ", "Tutar2 AŞ", "Binlik AŞ", "Kuruş AŞ", "Sıfır AŞ", "Tarih AŞ", "Birim AŞ"):
        assert by_name[name]["status"] == "unreadable", name
        assert by_name[name]["entry"] is None and not by_name[name]["selected"]
    assert "çek ya da senet" in by_name["Tür AŞ"]["messages"][0] and "verdiğimiz ya da aldığımız" in by_name["Yön AŞ"]["messages"][0]
    assert "üç harfli kod" in by_name["Birim AŞ"]["messages"][0]
    every = " ".join(m for r in rows for m in r["messages"])
    assert not any(code in every for code in ("TRY", "USD", "EUR", "GBP", "TL", "₺"))

    # A list with a row that is not ready writes nothing at all.
    res = await client.post(WRITE, headers=owner, json=_write_body(rows))
    assert res.status_code == 422 and "Hiçbir satır eklenmedi" in res.json()["error"]
    assert await _count(client) == 0
    # The owner fixes one row (the preview takes the corrected rows) and ticks only the ready ones.
    fixed = _write_body(rows)["rows"]
    fixed[1]["currency"] = "EUR"
    again = (await client.post(PREVIEW, headers=owner, json={"rows": fixed})).json()["data"]["rows"]
    assert again[1]["status"] == "ok"
    ready = [r for r in again if r["status"] == "ok"]
    assert (await client.post(WRITE, headers=owner, json=_write_body(ready))).status_code == 200
    assert await _count(client) == 2


async def test_a_possible_duplicate_is_flagged_unticked_and_needs_the_owner_to_let_it_through(client):
    owner, _, _ = await kullanici(client, "toplu-mukerrer@example.com")
    entered = await client.post(P, headers=owner, json={
        "instrument": "cheque", "direction": "payable", "counterparty": "Acme Ltd", "amount_cents": 12_500_75,
        "currency": "EUR", "due_date": "2030-12-31"})
    assert entered.status_code == 200
    rows = await _rows(
        client, owner,
        "çek\tverdiğimiz\t  ACME   ltd \t12.500,75\tEUR\t31.12.2030\t\t",     # same by name (case, spaces), amount, due day
        "çek\tverdiğimiz\tAcme Ltd\t12.500,75\tUSD\t31.12.2030\t\t",          # another currency: not the same fact
        "çek\tverdiğimiz\tYeni AŞ\t10\tEUR\t01.01.2031\t\t",
        "senet\taldığımız\tYeni AŞ\t10\tEUR\t01.01.2031\t\t",                 # repeats the row above, in this very list
    )
    assert [r["status"] for r in rows] == ["possible_duplicate", "ok", "ok", "possible_duplicate"]
    assert rows[0]["duplicate_of"] == {"kind": "existing", "id": entered.json()["data"]["id"]}
    assert rows[3]["duplicate_of"] == {"kind": "file", "row_no": 4}
    assert [r["selected"] for r in rows] == [False, True, True, False]
    assert all("Mükerrer olabilir" in rows[i]["messages"][0] for i in (0, 3))

    res = await client.post(WRITE, headers=owner, json=_write_body(rows))
    assert res.status_code == 422 and "Mükerrer" in res.json()["error"] and await _count(client) == 1
    res = await client.post(WRITE, headers=owner, json=_write_body(rows, **{"2": True}))   # row 2 of the file is a duplicate...
    assert res.status_code == 422                                                         # ...but row_no here is 2 = the first row in the list
    res = await client.post(WRITE, headers=owner, json=_write_body(rows, **{str(rows[0]["row_no"]): True, str(rows[3]["row_no"]): True}))
    assert res.status_code == 200 and res.json()["data"]["count"] == 4 and await _count(client) == 5


async def test_a_failure_while_writing_rolls_every_row_back(client, monkeypatch):
    owner, _, _ = await kullanici(client, "toplu-geri@example.com")
    rows = await _rows(client, owner, *GOOD)
    real = cek_senet_bulk.create_entry
    calls: list[int] = []

    async def refuse_third(*args, **kwargs):
        calls.append(1)
        if len(calls) == 3:
            raise EntryRefused("Cari adı gerekli.")
        return await real(*args, **kwargs)

    monkeypatch.setattr(cek_senet_bulk, "create_entry", refuse_third)
    res = await client.post(WRITE, headers=owner, json=_write_body(rows))
    assert res.status_code == 422 and res.json()["error"].startswith("4. satır eklenemedi") and len(calls) == 3
    assert await _count(client) == 0 and await _count(client, Decision) == 0   # the two before it are gone too

    calls.clear()

    async def break_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("disk doldu")
        return await real(*args, **kwargs)

    monkeypatch.setattr(cek_senet_bulk, "create_entry", break_second)
    with pytest.raises(RuntimeError):
        await client.post(WRITE, headers=owner, json=_write_body(rows))
    assert await _count(client) == 0 and await _count(client, Decision) == 0


async def test_only_writer_roles_may_use_any_bulk_route(client):
    owner, org_id, _ = await kullanici(client, "toplu-rol@example.com")
    heads = {role: await _member(client, f"toplu-{role}@example.com", org_id, role)
             for role in ("viewer", "analyst", "admin", "cfo", "smmm")}
    for role in ("viewer", "analyst"):
        h = heads[role]
        assert (await client.post(PREVIEW, headers=h, json=paste(GOOD[0]))).status_code == 403, role
        assert (await client.post(FILE_PREVIEW, headers=h, files={"file": ("a.csv", b"x", "text/csv")})).status_code == 403, role
        assert (await client.post(WRITE, headers=h, json={"rows": []})).status_code == 403, role
        assert (await client.get(TEMPLATE, headers=h)).status_code == 403, role
    assert (await client.get(TEMPLATE)).status_code in (401, 403)
    for role in ("admin", "cfo", "smmm"):
        assert (await client.post(PREVIEW, headers=heads[role], json=paste(GOOD[0]))).status_code == 200, role
        assert (await client.get(TEMPLATE, headers=heads[role])).status_code == 200, role
    assert await _count(client) == 0
    # One company's writer cannot see another's duplicates: the check reads the caller's company only.
    other, _, _ = await kullanici(client, "toplu-baska@example.com")
    await client.post(P, headers=owner, json={"instrument": "cheque", "direction": "payable", "counterparty": "Acme Ltd",
                                              "amount_cents": 12_500_75, "currency": "EUR", "due_date": "2030-12-31"})
    assert (await _rows(client, other, GOOD[0]))[0]["status"] == "ok"


async def test_the_template_round_trips_and_its_example_row_is_never_imported(client):
    owner, _, _ = await kullanici(client, "toplu-sablon@example.com")
    res = await client.get(TEMPLATE, headers=owner)
    assert res.status_code == 200 and res.headers["content-type"].startswith(XLSX)
    book = load_workbook(io.BytesIO(res.content))
    sheet = book["Çek-Senet"]
    assert [c.value for c in sheet[1]] == ["Tür", "Yön", "Karşı taraf", "Tutar", "Para birimi", "Vade", "Banka / keşideci", "Numara"]
    assert sheet.max_row == 2 and "örnek — silin" in [c.value for c in sheet[2]] and "Açıklama" in book.sheetnames

    # Untouched, it reads: header recognised, the fake row refused with its reason.
    up = await client.post(FILE_PREVIEW, headers=owner, files={"file": ("sablon.xlsx", res.content, XLSX)})
    (row,) = up.json()["data"]["rows"]
    assert row["status"] == "unreadable" and "örnek satır" in row["messages"][0] and row["row_no"] == 2

    # Filled in (example row replaced, one real row typed as Excel would hold it), it imports.
    sheet.delete_rows(2)
    sheet.append(["Çek", "Verdiğimiz", "Delta AŞ", "4.200,00", "EUR", "15.01.2031", "Garanti", "99"])
    sheet.append(["Senet", "Aldığımız", "Epsilon AŞ", 1500.5, "USD", datetime(2031, 2, 1), None, 7])
    out = io.BytesIO()
    book.save(out)
    filled = await client.post(FILE_PREVIEW, headers=owner, files={"file": ("dolu.xlsx", out.getvalue(), XLSX)})
    rows = filled.json()["data"]["rows"]
    assert [r["status"] for r in rows] == ["ok", "ok"]
    assert [(r["entry"]["amount"], r["entry"]["due"], r["entry"]["number"]) for r in rows] == [
        (4_200_00, "2031-01-15", "99"), (1_500_50, "2031-02-01", "7")]
    assert (await client.post(WRITE, headers=owner, json=_write_body(rows))).json()["data"]["count"] == 2

    csv = await client.get(f"{TEMPLATE}?format=csv", headers=owner)
    assert csv.status_code == 200 and csv.content.startswith("﻿Tür;Yön".encode())
    again = await client.post(FILE_PREVIEW, headers=owner, files={"file": ("sablon.csv", csv.content, "text/csv")})
    assert [r["status"] for r in again.json()["data"]["rows"]] == ["unreadable"]


async def test_formula_cells_are_text_and_never_evaluated(client):
    owner, _, _ = await kullanici(client, "toplu-formul@example.com")
    evil = '=HYPERLINK("http://kotu.example","tıkla")'
    rows = await _rows(
        client, owner,
        f"çek\tverdiğimiz\t{evil}\t100\tEUR\t31.12.2030\t@SUM(A1)\t+1+1",
        "çek\tverdiğimiz\tFormül AŞ\t=1+1\tEUR\t31.12.2030\t\t",
        "çek\tverdiğimiz\t-2+3 AŞ\t100\t=A1\t31.12.2030\t\t",
    )
    assert rows[0]["status"] == "ok" and rows[0]["entry"]["counterparty"] == evil          # kept as the characters it is
    assert (rows[0]["entry"]["bank"], rows[0]["entry"]["number"]) == ("@SUM(A1)", "+1+1")
    assert rows[1]["status"] == "unreadable" and rows[2]["status"] == "unreadable"
    assert (await client.post(WRITE, headers=owner, json=_write_body(rows[:1]))).status_code == 200
    async with client._maker() as db:
        item = (await db.execute(select(OpenItem))).scalar_one()
    assert item.counterparty == evil and item.description == "Banka: @SUM(A1) · No: +1+1"

    # A real formula cell in a workbook holds only what Excel saved with it: this one was never calculated, so it is empty.
    book = Workbook()
    book.active.append(["Tür", "Yön", "Karşı taraf", "Tutar", "Para birimi", "Vade"])
    book.active.append(["çek", "verdiğimiz", "Hücre AŞ", "=SUM(1,2)", "EUR", "31.12.2030"])
    out = io.BytesIO()
    book.save(out)
    up = await client.post(FILE_PREVIEW, headers=owner, files={"file": ("f.xlsx", out.getvalue(), XLSX)})
    (row,) = up.json()["data"]["rows"]
    assert row["status"] == "missing" and "tutar" in row["messages"][0] and row["fields"]["amount"] == ""


async def test_limits_and_unreadable_files_are_refused_whole_with_a_clear_message(client):
    owner, _, _ = await kullanici(client, "toplu-sinir@example.com")
    row = "çek\tverdiğimiz\tAcme Ltd\t100\tEUR\t31.12.2030\t\t"
    ok = await client.post(PREVIEW, headers=owner, json={"text": "\n".join([HEADER, *[row] * 500])})
    assert ok.status_code == 200 and len(ok.json()["data"]["rows"]) == 500
    over = await client.post(PREVIEW, headers=owner, json={"text": "\n".join([HEADER, *[row] * 501])})
    assert over.status_code == 422 and "en çok 500 satır" in over.json()["error"] and "Hiçbir satır okunmadı" in over.json()["error"]
    rows = (await client.post(PREVIEW, headers=owner, json={"text": "\n".join([HEADER, row])})).json()["data"]["rows"]
    too_many = [{"row_no": i + 1, **rows[0]["fields"]} for i in range(501)]
    assert (await client.post(PREVIEW, headers=owner, json={"rows": too_many})).status_code == 422
    assert (await client.post(WRITE, headers=owner, json={"rows": too_many})).status_code == 422

    none = await client.post(PREVIEW, headers=owner, json={"text": "Tür\tYön\nçek\tverdiğimiz"})
    assert none.status_code == 422 and "Şu sütunlar bulunamadı" in none.json()["error"] and "tutar" in none.json()["error"]
    nothing = await client.post(PREVIEW, headers=owner, json={"text": "merhaba\ndünya"})
    assert nothing.status_code == 422 and "sütun başlıkları bulunamadı" in nothing.json()["error"]
    assert (await client.post(PREVIEW, headers=owner, json={})).status_code == 422
    assert (await client.post(PREVIEW, headers=owner, json={"text": "x", "rows": []})).status_code == 422
    assert (await client.post(FILE_PREVIEW, headers=owner, files={"file": ("a.pdf", b"x", "application/pdf")})).status_code == 422
    broken = await client.post(FILE_PREVIEW, headers=owner, files={"file": ("a.xlsx", b"not a zip", XLSX)})
    assert broken.status_code == 422 and broken.json()["error"]
    big = await client.post(FILE_PREVIEW, headers=owner, files={"file": ("a.csv", b"a" * (2 * 1024 * 1024 + 1), "text/csv")})
    assert big.status_code == 422 and "2 MB" in big.json()["error"]
    assert (await client.post(WRITE, headers=owner, json={"rows": []})).status_code == 422


@pytest.mark.parametrize("text,cents", [
    ("1.250,50", 125_050), ("1250,5", 125_050), ("1.250", 125_000), ("1250.50", 125_050), ("12.50", 1_250), ("100", 10_000),
    ("0,01", 1), ("1 250,50", 125_050), ("1.234.567,89", 123_456_789),
])
def test_amounts_are_read_in_turkish_writing_or_plain(text, cents):
    assert parse_amount(text) == cents


@pytest.mark.parametrize("text", ["1,250", "1,250.50", "1.25.0", "12,5,5", "-5", "abc", "1.2345", "0", "0,00", "99999999999999"])
def test_a_doubtful_amount_is_refused_not_guessed(text):
    with pytest.raises(ValueError):
        parse_amount(text)


@pytest.mark.parametrize("text,day", [("31.12.2030", (2030, 12, 31)), ("1/2/2030", (2030, 2, 1)), ("2030-01-31", (2030, 1, 31)),
                                      ("2030-01-31 00:00:00", (2030, 1, 31)), ("05-06-2030", (2030, 6, 5))])
def test_dates_are_day_month_year_or_iso(text, day):
    assert parse_due(text).timetuple()[:3] == day


@pytest.mark.parametrize("text", ["31.12.30", "13.13.2030", "2030/12/31", "yarın", "01.01.1900", "01.01.2500", ""])
def test_a_doubtful_date_is_refused(text):
    with pytest.raises(ValueError):
        parse_due(text)


def test_refusal_is_a_sentence_for_the_owner():
    with pytest.raises(BulkRefused) as err:
        cek_senet_bulk.table_from_text("a\tb\n1\t2")
    assert err.value.detail.startswith("Dosyada sütun başlıkları bulunamadı")
