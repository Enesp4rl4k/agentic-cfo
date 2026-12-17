# ruff: noqa: F811
"""What a revenue (or expense) figure is made of, and when a sale may count twice (`services/revenue_split`).

The rehearsal's own files (tests/fixtures/prova2) are the main case: 1.252.700,50 came in through the bank and
500.650,00 is still uncollected on the open-invoice list ("Kalan Tutar": what is STILL unpaid, so the receipts paid other
invoices). That is not a double count and the figure says so by saying nothing: the note appears only where a bank line
may really have paid an invoice that is also counted, and income and expense are judged apart.
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.organization import Organization
from tests.api_helpers import arka_plan_bitsin
from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401  (shared client fixture)
from tests.test_prova2_guven import env, yukle  # noqa: F401

pytestmark = pytest.mark.real_currency

OWN_VKN = "1234567890"


def _bank(rows: list[tuple[str, str, int]], opening: int = 100_000_00) -> bytes:
    """A TL statement: (date, description, kuruş signed). Running balance kept."""
    def tl(k: int) -> str:
        return f"{abs(k) // 100:,}".replace(",", ".") + f",{abs(k) % 100:02d}"
    lines = ["Örnek Bank A.Ş. - Hesap Hareketleri (TL vadesiz)", "Hesap Sahibi: Örnek Pilot Gıda Ltd.",
             "IBAN: TR00 0000 0000 0000 0000 0000 99", f"Açılış Bakiyesi: {tl(opening)}", ""]
    lines.append("Tarih;Açıklama;Tutar;Bakiye;Para Birimi")
    balance = opening
    for day, text, kurus in rows:
        balance += kurus
        sign = "-" if kurus < 0 else ""
        lines.append(f"{day};{text};{sign}{tl(kurus)};{tl(balance)};TRY")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _invoice(*, number: str, day: str, seller: tuple[str, str], buyer: tuple[str, str], amount: str) -> bytes:
    def party(tag: str, vkn: str, name: str) -> str:
        return (f'<cac:{tag}><cac:Party><cac:PartyIdentification><cbc:ID schemeID="VKN">{vkn}</cbc:ID></cac:PartyIdentification>'
                f"<cac:PartyName><cbc:Name>{name}</cbc:Name></cac:PartyName></cac:Party></cac:{tag}>")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
<cbc:UUID>{number.lower().replace("gib", "e5b7a120-0000-4567-89ab-")}00000000</cbc:UUID><cbc:ID>{number}</cbc:ID>
<cbc:InvoiceTypeCode>SATIS</cbc:InvoiceTypeCode><cbc:ProfileID>TICARIFATURA</cbc:ProfileID>
<cbc:IssueDate>{day}</cbc:IssueDate><cbc:DocumentCurrencyCode>TRY</cbc:DocumentCurrencyCode>
{party("AccountingSupplierParty", *seller)}{party("AccountingCustomerParty", *buyer)}
<cac:LegalMonetaryTotal><cbc:LineExtensionAmount currencyID="TRY">{amount}</cbc:LineExtensionAmount>
<cbc:TaxExclusiveAmount currencyID="TRY">{amount}</cbc:TaxExclusiveAmount>
<cbc:TaxInclusiveAmount currencyID="TRY">{amount}</cbc:TaxInclusiveAmount>
<cbc:PayableAmount currencyID="TRY">{amount}</cbc:PayableAmount></cac:LegalMonetaryTotal>
<cac:InvoiceLine><cbc:ID>1</cbc:ID><cbc:InvoicedQuantity unitCode="C62">1</cbc:InvoicedQuantity>
<cbc:LineExtensionAmount currencyID="TRY">{amount}</cbc:LineExtensionAmount>
<cac:Item><cbc:Name>Hizmet</cbc:Name></cac:Item><cac:Price><cbc:PriceAmount currencyID="TRY">{amount}</cbc:PriceAmount></cac:Price>
</cac:InvoiceLine></Invoice>""".encode()


async def _summary(client, headers) -> dict:
    r = await client.get("/api/v1/ledger/summary", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


async def _own_vkn(env) -> None:
    client, _, org_id, _ = env
    async with client._maker() as db:
        org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one()
        org.vkn = OWN_VKN
        await db.commit()


def _adds_up(parts: dict) -> None:
    for side in ("income", "expense"):
        p = parts[side]
        assert p["cash_cents"] + p["open_cents"] + p["book_cents"] + p["unknown_cents"] == p["total_cents"], (side, p)


# ── the rehearsal's files ────────────────────────────────────────────────────────────────────────────────────────

async def test_the_rehearsals_revenue_is_the_bank_receipts_plus_what_is_still_unpaid_and_no_double_count_is_claimed(env):
    client, headers, _, _ = env
    await yukle(env, "banka-tl-ekstre.csv")
    await yukle(env, "acik-alacaklar.csv")
    await yukle(env, "acik-borclar.csv", yon="sign_inverted")

    # Before the company currency is chosen: no headline, every currency on its own, the endpoint answers.
    before = await _summary(client, headers)
    assert before["base_state"] == "ambiguous" and before["currency"] is None
    tl = before["parts"]["TRY"]
    assert tl["income"] == {"total_cents": 175_335_050, "cash_cents": 125_270_050, "open_cents": 50_065_000, "book_cents": 0, "unknown_cents": 0}
    assert tl["double_count"] == [] and tl["at_most"] == {"income": 0, "expense": 0}
    _adds_up(tl)

    r = await client.post("/api/v1/org/base-currency", headers=headers, json={"currency": "TRY"})
    assert r.status_code == 200, r.text
    after = await _summary(client, headers)
    assert after["revenue_cents"] == 175_335_050                          # as on master: the same figure, now explained
    assert after["parts"]["TRY"]["income"]["cash_cents"] == 125_270_050
    assert after["parts"]["TRY"]["income"]["open_cents"] == 50_065_000
    assert after["parts"]["TRY"]["double_count"] == [] and after["parts"]["TRY"]["at_most"] == {"income": 0, "expense": 0}
    for side in ("income", "expense"):
        _adds_up(after["parts"]["TRY"])
        assert after["parts"]["TRY"][side]["total_cents"] == after[f"{side if side == 'expense' else 'revenue'}_cents"]


async def test_the_company_pnl_carries_the_same_split_in_lira(env):
    import uuid

    from app.agents import orchestrator
    from app.services.company_view import ledger_view

    client, headers, org_id, _ = env
    await client.post("/api/v1/org/base-currency", headers=headers, json={"currency": "TRY"})
    await yukle(env, "banka-tl-ekstre.csv")
    await yukle(env, "acik-alacaklar.csv")
    async with client._maker() as db:
        view = await ledger_view(db, org_id)
    assert view is not None and view.parts["income"]["open_cents"] == 50_065_000
    result = await orchestrator.run_cfo_pipeline(
        job_id=str(uuid.uuid4()), file_path="", file_type="ledger", org_id=org_id, ledger_view=view.for_pipeline())
    pnl = result["dashboard_json"]["pnl"]
    assert pnl["revenue"] == 1_753_350.50                                  # as on master
    assert pnl["revenue_parts"]["cash"] == 1_252_700.50 and pnl["revenue_parts"]["open"] == 500_650.00
    assert pnl["revenue_parts"]["total"] == pnl["revenue"] and pnl["double_count"] == []


# ── where a sale may really count twice ──────────────────────────────────────────────────────────────────────────

async def test_an_invoice_document_and_a_later_receipt_of_the_same_party_say_how_much_may_count_twice(env):
    client, headers, _, _ = env
    await _own_vkn(env)
    await client.post("/api/v1/org/base-currency", headers=headers, json={"currency": "TRY"})
    xml = _invoice(number="GIB2026000000042", day="2026-12-01", seller=(OWN_VKN, "Örnek Pilot Gıda Ltd."),
                   buyer=("9876543210", "Beta Holding A.S."), amount="120000.00")
    await yukle(env, "fatura-beta.xml", icerik=xml)
    await yukle(env, "banka-kismi.csv", icerik=_bank([
        ("10.12.2026", "Gelen havale - BETA HOLDING A.S.", 30_000_00),      # a part payment: no rule ties it to the invoice
        ("11.12.2026", "Kira ödemesi - Örnek Gayrimenkul", -5_000_00),
    ]))
    s = await _summary(client, headers)
    tl = s["parts"]["TRY"]
    _adds_up(tl)
    assert tl["income"]["total_cents"] == 150_000_00                       # the figure stays as it is
    assert tl["income"]["cash_cents"] == 30_000_00 and tl["income"]["open_cents"] == 120_000_00
    (note,) = [d for d in tl["double_count"] if d["direction"] == "income"]
    assert note["reason"] == "invoice_before_receipt" and note["counted_twice"] is True
    assert (note["open_cents"], note["bank_cents"], note["at_most_cents"]) == (120_000_00, 30_000_00, 30_000_00)
    assert tl["at_most"] == {"income": 30_000_00, "expense": 0}             # the other direction is untouched
    assert tl["expense"]["total_cents"] == 5_000_00 and tl["expense"]["open_cents"] == 0


async def test_a_receipt_dated_before_the_invoice_is_not_said_to_pay_it(env):
    client, headers, _, _ = env
    await _own_vkn(env)
    await client.post("/api/v1/org/base-currency", headers=headers, json={"currency": "TRY"})
    await yukle(env, "fatura-beta.xml", icerik=_invoice(
        number="GIB2026000000043", day="2026-12-10", seller=(OWN_VKN, "Örnek Pilot Gıda Ltd."),
        buyer=("9876543210", "Beta Holding A.S."), amount="120000.00"))
    await yukle(env, "banka-once.csv", icerik=_bank([("02.12.2026", "Gelen havale - BETA HOLDING A.S.", 30_000_00)]))
    tl = (await _summary(client, headers))["parts"]["TRY"]
    assert tl["double_count"] == [] and tl["at_most"] == {"income": 0, "expense": 0}


async def test_an_expense_side_note_never_touches_income(env):
    client, headers, _, _ = env
    await _own_vkn(env)
    await client.post("/api/v1/org/base-currency", headers=headers, json={"currency": "TRY"})
    invoice_job = await yukle(env, "fatura-tedarik.xml", icerik=_invoice(
        number="GIB2026000000044", day="2026-12-01", seller=("5555555555", "Gamma Tedarik A.S."),
        buyer=(OWN_VKN, "Örnek Pilot Gıda Ltd."), amount="40000.00"))
    # A supplier invoice waits for its approval like any held result: the owner approves it, then it is in the books.
    r = await client.post(f"/api/v1/analysis/{invoice_job}/approve", json={}, headers=headers)
    assert r.status_code == 200, r.text
    from app.services.review_continuation import devam_et

    await devam_et(invoice_job)
    await arka_plan_bitsin()
    await yukle(env, "banka-gider.csv", icerik=_bank([
        ("09.12.2026", "Giden havale - GAMMA TEDARIK A.S.", -15_000_00),
        ("12.12.2026", "Gelen havale - TEZGAH SATISI", 8_000_00),
    ]))
    sm = await _summary(client, headers)
    tl = sm["parts"]["TRY"]
    _adds_up(tl)
    assert tl["expense"]["open_cents"] == 40_000_00 and tl["expense"]["cash_cents"] == 15_000_00
    assert tl["at_most"] == {"income": 0, "expense": 15_000_00}
    assert [d["direction"] for d in tl["double_count"]] == ["expense"]
    assert tl["income"] == {"total_cents": 8_000_00, "cash_cents": 8_000_00, "open_cents": 0, "book_cents": 0, "unknown_cents": 0}


async def test_a_pending_proposal_changes_no_figure_and_says_how_much_may_already_be_paid(env):
    client, headers, _, _ = env
    await client.post("/api/v1/org/base-currency", headers=headers, json={"currency": "TRY"})
    await yukle(env, "acik-alacaklar.csv")
    alone = (await _summary(client, headers))["parts"]["TRY"]
    # The same amount as an open invoice (24.500,00), no name in the description: a proposal nobody has answered.
    await yukle(env, "banka-oneri.csv", icerik=_bank([("14.12.2026", "Gelen havale - FATURA ODEMESI", 24_500_00)]))
    tl = (await _summary(client, headers))["parts"]["TRY"]
    _adds_up(tl)
    assert tl["income"]["total_cents"] == alone["income"]["total_cents"]    # the proposal changed no figure
    (note,) = tl["double_count"]
    assert note["reason"] == "proposal" and note["counted_twice"] is False and note["at_most_cents"] == 24_500_00
    assert tl["at_most"]["income"] == 0 and tl["may_be_paid"]["income"] == 24_500_00


async def test_an_invoice_nothing_follows_is_said_to_be_unknown_never_received_in_the_bank(env):
    """No open item exists for an invoice without a readable counterparty or for a return: no evidence it was paid."""
    from sqlalchemy import delete

    from app.models.open_item import OpenItem

    client, headers, org_id, _ = env
    await yukle(env, "acik-alacaklar.csv")
    async with client._maker() as db:
        await db.execute(delete(OpenItem).where(OpenItem.org_id == org_id))
        await db.commit()
    tl = (await _summary(client, headers))["parts"]["TRY"]
    _adds_up(tl)
    assert tl["income"]["cash_cents"] == 0 and tl["income"]["unknown_cents"] == 50_065_000
