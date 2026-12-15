"""The "Geçen haftadan bu yana" block of the Monday e-mail: the sentences, the missing picture, and that it rides
in the e-mail the briefing writes."""
from __future__ import annotations

from datetime import date

import pytest_asyncio
from sqlalchemy import select

from app.core.clock import pinned
from app.models.outbox_message import OutboxMessage
from app.services.briefing_delivery import enqueue_briefing_emails
from app.services.monday_briefing import assemble_monday_briefing
from app.services.weekly_change import compute_weekly_change
from app.services.weekly_change_mail import NO_PREVIOUS_LINE, change_lines
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement, upload
from tests.weekly_change_helpers import (
    WEEK_A,
    WEEK_B,
    add_item,
    last_week,
    this_week,
    write_picture,
)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _lines(client, org_id: str) -> list[str]:
    with pinned(WEEK_B, tick=False):
        async with client._maker() as db:
            return change_lines(await compute_weekly_change(db, org_id, today=date(2026, 12, 14)), "https://app.test")


async def test_the_block_states_both_sides_the_difference_and_where_it_comes_from(client):
    _, org_id, user_id = await kullanici(client, "degisim-posta@example.com")
    ids = await last_week(client, org_id)
    await this_week(client, org_id, ids, user_id)
    (block,) = await _lines(client, org_id)
    lines = block.split("\n")
    assert lines[0] == "Geçen haftadan bu yana (karşılaştırılan özet: 7 Aralık 2026, 7 gün önce):"
    assert ("- Banka bakiyesi (TRY): ₺100.000,00 (6 Aralık 2026 tarihli ekstre) → ₺120.000,00 (13 Aralık 2026 tarihli ekstre); "
            "fark +₺20.000,00. Bu fark yeni yüklenen ekstreden geliyor.") in lines
    assert "- Banka bakiyesi (USD): geçen özette yok → 5.000,00 USD (12 Aralık 2026 tarihli ekstre)." in lines
    assert "- Tahsil edilen: 1 alacak, ₺10.000,00 (1 tanesi hafta içinde oldu)." in lines
    assert ("- Vadesi yeni geçen: 3 alacak (₺30.000,00); 0 ödeme (—)." in lines)
    assert "- Ödenen borçlar: 1 kalem, ₺10.000,00 (1 tanesi yeni yüklenen veriden geliyor)." in lines
    assert "- Yeni veri: 2 dosya yüklendi, 1 satır eklendi, 1 kayıt incelemenizi bekliyor." in lines
    assert lines[-1] == "Ayrıntı ve kayıtlar: https://app.test/bu-hafta#degisim"
    assert not any(w in block.lower() for w in ("yüzünden", "iyi hafta", "kötü hafta", "sayesinde"))


async def test_with_no_picture_of_last_week_the_block_is_the_one_sentence(client):
    _, org_id, _ = await kullanici(client, "degisim-posta-yok@example.com")
    assert await _lines(client, org_id) == [NO_PREVIOUS_LINE]
    assert NO_PREVIOUS_LINE == "Geçen haftadan bu yana: Geçen hafta için kayıtlı bir özet yok."
    assert change_lines(None) == []


async def test_a_stale_statement_is_called_stale_in_the_block(client):
    _, org_id, _ = await kullanici(client, "degisim-posta-eski@example.com")
    await last_week(client, org_id)
    (block,) = await _lines(client, org_id)
    assert "Bu haftanın ekstresi 8 günlük; karşılaştırma güncel değil." in block
    assert "fark ₺0,00." in block  # the same statement on both sides: a zero is written, not hidden


async def test_a_row_with_both_sides_empty_is_left_out(client):
    _, org_id, _ = await kullanici(client, "degisim-posta-bos@example.com")
    with pinned(WEEK_A, tick=False):
        await upload(client, org_id, meta=statement("2026-12-06", 1_000_00), filename="x.csv")
        await add_item(client, org_id, 1)
        await write_picture(client, org_id, date(2026, 12, 7))
    (block,) = await _lines(client, org_id)
    for title in ("Tahsil edilen", "Vadesi yeni geçen", "Sözler", "Ödenen borçlar", "Önümüzdeki 14 güne", "Yeni veri", "Alınan kararlar"):
        assert title not in block


async def test_the_e_mail_carries_the_block_before_the_dated_footer(client):
    _, org_id, user_id = await kullanici(client, "degisim-posta-giden@example.com")
    ids = await last_week(client, org_id)
    await this_week(client, org_id, ids, user_id)
    with pinned(WEEK_B, tick=False):
        async with client._maker() as db:
            briefing = await assemble_monday_briefing(db, org_id, anchor_date=date(2026, 12, 14))
            await enqueue_briefing_emails(db, org_id, briefing, anchor_date=date(2026, 12, 14))
            await db.commit()
            body = (await db.execute(select(OutboxMessage).where(OutboxMessage.org_id == org_id))).scalars().first().body
    assert body.index("Geçen haftadan bu yana (") < body.index("tarihli verilere göre hazırlanmıştır.")
