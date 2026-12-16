"""What each e-mail says: one language, the product's name, Turkish role names and dates, acronyms kept.

Every kind the backend writes is rendered here and read as the recipient would. Nothing is sent: the
rows are the outbox's and the sender is a recorded no-op under pytest.
"""
from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.core.turkish import long_date, lower_first
from app.models.organization import Organization
from app.models.outbox_message import OutboxMessage
from app.services import mail_text, outbox_immediate, outbox_transport
from app.services.briefing_delivery import _message as briefing_message
from app.services.monday_briefing import _generate_deterministic_sentences
from tests.db_helpers import gecici_oturum

EXPIRES = datetime(2026, 11, 25, 9, 0, tzinfo=UTC)
# Words that only an English sentence has; none may appear in a Turkish mail (and the reverse below).
ENGLISH_WORDS = re.compile(r"\b(you|your|the|invited|invitation|password|expires|ignore|account|link)\b", re.I)
TURKISH_WORDS = re.compile(r"\b(sizi|şifre|şifrenizi|bağlantı|hesabınız|davet|geçerlidir|saygılarımızla)\b", re.I)


@pytest_asyncio.fixture
async def db():
    import app.models  # noqa: F401

    async with gecici_oturum() as session:
        session.add(Organization(id="org-tr", name="Örnek Ltd", slug="ornek", locale="tr-TR"))
        session.add(Organization(id="org-en", name="Sample Ltd", slug="sample", locale="en-US"))
        await session.flush()
        yield session


def _assert_turkish(text: str) -> None:
    assert not ENGLISH_WORDS.findall(text), text
    assert "Tiphys" in text
    assert "Saygılarımızla,\nTiphys" in text
    assert "\n--\nBu e-postayı" in text


def _assert_english(text: str) -> None:
    assert not TURKISH_WORDS.findall(text), text
    assert "Kind regards,\nTiphys" in text
    assert "\n--\nYou are receiving this" in text


async def test_org_invite_in_turkish_with_role_label_and_date(db):
    row = await outbox_immediate.enqueue_org_invite(
        db, invite_id="i1", org_id="org-tr", email="a@x.com", org_name="Örnek Ltd", role="viewer",
        accept_url="https://app.example/auth/accept-invite?token=t", expires_at=EXPIRES,
    )
    assert row.subject == "Tiphys: Örnek Ltd şirketine davet edildiniz"
    _assert_turkish(row.body)
    assert "Rolünüz: İzleyici." in row.body and "viewer" not in row.body
    assert "25 Kasım 2026 tarihine kadar" in row.body and "2026-11-25" not in row.body
    assert "https://app.example/auth/accept-invite?token=t" in row.body


async def test_read_only_invite_addresses_the_reader_as_siz_and_names_the_month_end_package(db):
    row = await outbox_immediate.enqueue_org_invite(
        db, invite_id="i4", org_id="org-tr", email="a@x.com", org_name="Örnek Ltd", role="viewer",
        accept_url="https://app.example/x", expires_at=EXPIRES,
    )
    assert "Hiçbir şeyi değiştiremezsiniz, onay veremezsiniz, dosya yükleyemezsiniz ve ay sonu paketini kullanamazsınız" in row.body
    assert "değiştiremez, onay" not in row.body  # the third person ("onay veremez") mixed with "siz" is gone


async def test_org_invite_in_english_when_the_organisation_locale_is_english(db):
    row = await outbox_immediate.enqueue_org_invite(
        db, invite_id="i2", org_id="org-en", email="a@x.com", org_name="Sample Ltd", role="cfo",
        accept_url="https://app.example/x", expires_at=EXPIRES,
    )
    assert row.subject == "Tiphys: you have been invited to Sample Ltd"
    _assert_english(row.body)
    assert "Your role: CFO." in row.body and "valid until 25 November 2026" in row.body


async def test_unknown_role_gets_neutral_wording_without_the_code(db):
    row = await outbox_immediate.enqueue_org_invite(
        db, invite_id="i3", org_id="org-tr", email="a@x.com", org_name="Örnek Ltd", role="superuser",
        accept_url="https://app.example/x", expires_at=EXPIRES,
    )
    assert "superuser" not in row.body and "Rolünüz" not in row.body
    assert "davet edildiniz" in row.body


async def test_pilot_invite_has_no_organisation_so_it_is_turkish(db):
    row = await outbox_immediate.enqueue_pilot_invite(
        db, invite_id="p1", email="a@x.com", company_name="Yeni A.Ş.", register_url="https://app.example/p",
        expires_at=EXPIRES,
    )
    assert row.subject == "Tiphys'e davet edildiniz: Yeni A.Ş."
    _assert_turkish(row.body)
    assert "25 Kasım 2026 tarihine kadar" in row.body


@pytest.mark.parametrize("org_id, check", [("org-tr", _assert_turkish), ("org-en", _assert_english), (None, _assert_turkish)])
async def test_password_reset_language_follows_the_locale(db, org_id, check):
    row = await outbox_immediate.enqueue_password_reset(
        db, token_id=f"r-{org_id}", org_id=org_id, email="a@x.com", reset_url="https://app.example/r#token=t",
        expires_minutes=30,
    )
    check(row.body)
    assert row.subject.startswith("Tiphys: ")
    assert "30 " in row.body and "https://app.example/r#token=t" in row.body
    if org_id is None or org_id == "org-tr":
        assert row.subject == "Tiphys: şifrenizi sıfırlayın"


async def test_email_verification_account_exists_and_login_locked(db):
    verify = await outbox_immediate.enqueue_email_verification(
        db, token_id="v1", org_id="org-tr", email="a@x.com", verify_url="https://app.example/v#token=t",
        expires_hours=24,
    )
    exists = await outbox_immediate.enqueue_account_exists(
        db, user_id="u1", org_id="org-tr", email="a@x.com", login_url="https://app.example/l",
        reset_url="https://app.example/f",
    )
    locked = await outbox_immediate.enqueue_login_locked(
        db, key_ref="k1", org_id="org-tr", email="a@x.com", lock_minutes=15,
    )
    for row in (verify, exists, locked):
        _assert_turkish(row.body)
        assert row.subject.startswith("Tiphys: ")
    assert verify.subject == "Tiphys: e-posta adresinizi doğrulayın"
    assert exists.subject == "Tiphys: bu adresle zaten bir hesabınız var"
    assert locked.subject == "Tiphys: hesabınıza başarısız giriş denemeleri yapıldı"
    english = await outbox_immediate.enqueue_login_locked(
        db, key_ref="k2", org_id="org-en", email="a@x.com", lock_minutes=15,
    )
    _assert_english(english.body)


async def test_connection_test_is_one_language(db):
    from app.models.alert_preference import AlertPreference

    db.add(AlertPreference(org_id="org-tr", email_recipients=json.dumps(["a@x.com"])))
    await db.flush()
    row = await outbox_immediate.enqueue_connection_test(
        db, test_id="c1", org_id="org-tr", channel="email", destination="a@x.com",
    )
    assert row.subject == "Tiphys: Bağlantı testi"
    _assert_turkish(row.body)
    assert "Connection test" not in row.body


def _briefing(**over):
    base = {
        "week_start": "2026-11-25", "week_end": "2026-12-01", "runway_line": None, "runway_level": None,
        "runway_attention": False, "sentence_radar": "Radar cümlesi.", "sentence_obligation": "Yükümlülük cümlesi.",
        "sentence_action": "Eylem cümlesi.",
    }
    return SimpleNamespace(**{**base, **over})


def test_monday_briefing_subject_and_body_use_turkish_dates_and_the_brand():
    subject, body = briefing_message(_briefing(), date(2026, 11, 24))
    assert subject == "Tiphys Pazartesi bülteni — 25 Kasım 2026"
    assert "Hafta: 25 Kasım 2026 – 1 Aralık 2026" in body
    assert "24 Kasım 2026 tarihli verilere göre hazırlanmıştır." in body
    assert re.search(r"\d{4}-\d{2}-\d{2}", subject + body) is None
    _assert_turkish(body)


def test_briefing_not_included_keeps_acronyms_and_separates_sentences():
    _, _, third = _generate_deterministic_sentences(
        0, 100_00, 100_00, "", 0, None, "", "", 0,
        not_included=[
            "Vergi ve SGK yükümlülükleri", "Çek ve senetler",
            "Şirket para birimi henüz onaylanmadı: radar yalnızca TRY kalemlerini içeriyor",
            "USD kalemleri (2; 100 ödeme): TRY'ye çevrilmedi, radarda yok",
        ],
    )
    assert "Radara dahil değil: vergi ve SGK yükümlülükleri; çek ve senetler; şirket para birimi henüz " in third
    assert "onaylanmadı — radar yalnızca TRY kalemlerini içeriyor;" in third
    assert "; USD kalemleri (2; 100 ödeme) — TRY'ye çevrilmedi, radarda yok." in third
    assert "sgk" not in third and "try " not in third


def test_lower_first_is_turkish_aware_and_keeps_acronyms():
    assert lower_first("İzleyici sayısı") == "izleyici sayısı"
    assert lower_first("Işık kaydı") == "ışık kaydı"
    assert lower_first("SGK primi") == "SGK primi"
    assert lower_first("KDV ve SGK") == "KDV ve SGK"
    assert lower_first("TRY kalemleri") == "TRY kalemleri"
    assert lower_first("2 kayıt bekliyor") == "2 kayıt bekliyor"
    assert lower_first("Vergi ve SGK yükümlülükleri") == "vergi ve SGK yükümlülükleri"
    assert "̇" not in lower_first("İ")
    assert lower_first("") == ""


def test_long_date_in_both_languages():
    assert long_date(date(2026, 11, 25)) == "25 Kasım 2026"
    assert long_date("2026-12-01T10:00:00") == "1 Aralık 2026"
    assert long_date(date(2026, 3, 5), "en") == "5 March 2026"


def test_role_labels_mirror_the_invitation_page():
    messages = (Path(__file__).resolve().parents[2] / "frontend/src/lib/i18n/messages/tr.ts").read_text(encoding="utf-8")
    block = re.search(r"orgSwitcher: \{.*?roles: \{(.*?)\}", messages, re.S)
    assert block, "orgSwitcher.roles not found in tr.ts"
    frontend = dict(re.findall(r'(\w+): "([^"]+)"', block.group(1)))
    assert frontend == mail_text.ROLE_LABELS["tr"]
    assert mail_text.role_label("VIEWER ") == "İzleyici"
    assert mail_text.role_label("nope") is None and mail_text.role_label(None) is None


async def test_user_controlled_names_cannot_inject_headers_or_markup(db):
    hostile = "Acme\r\nBcc: evil@x.com <script>alert(1)</script>"
    invite = await outbox_immediate.enqueue_org_invite(
        db, invite_id="h1", org_id="org-tr", email="a@x.com", org_name=hostile, role="viewer",
        accept_url="https://app.example/x", expires_at=EXPIRES,
    )
    pilot = await outbox_immediate.enqueue_pilot_invite(
        db, invite_id="h2", email="a@x.com", company_name=hostile, register_url="https://app.example/x",
        expires_at=EXPIRES,
    )
    for row in (invite, pilot):
        assert "\r" not in row.subject and "\n" not in row.subject
        assert "Bcc: evil@x.com" in row.subject  # text on one line is harmless; it is not a header
        assert (await outbox_transport.send_plain_email("a@x.com", row.subject, row.body)) == "sent:noop"
    # a subject that did carry a line break would be refused by the sender, never sent
    assert await outbox_transport.send_plain_email("a@x.com", "x\r\nBcc: e@x.com", "b") == "failed:header_injection_refused"
    assert await outbox_transport.send_plain_email("a@x.com\r\nBcc: e@x.com", "x", "b") == "failed:header_injection_refused"
    # plain text only: no HTML part exists, so a tag is shown as text and never interpreted
    assert not hasattr(outbox_transport, "send_html_email")


def test_from_header_carries_the_brand_name():
    assert outbox_transport.sender_header("noreply@aicfo.app", "Tiphys") == "Tiphys <noreply@aicfo.app>"
    assert outbox_transport.sender_header("Ayşe <a@b.co>", "Tiphys").endswith("<a@b.co>")
    flat = outbox_transport.sender_header("noreply@x.co", "Ti\r\nBcc: e@x.co")
    assert "\r" not in flat and "\n" not in flat


async def test_rows_are_written_once_per_key(db):
    await outbox_immediate.enqueue_org_invite(
        db, invite_id="d1", org_id="org-tr", email="a@x.com", org_name="Örnek", role="owner",
        accept_url="https://app.example/x", expires_at=EXPIRES,
    )
    rows = (await db.execute(select(OutboxMessage).where(OutboxMessage.key == "org_invite:d1"))).scalars().all()
    assert len(rows) == 1


async def test_viewer_invitation_says_who_invited_that_it_is_read_only_and_can_be_withdrawn(db):
    tr = await outbox_immediate.enqueue_org_invite(
        db, invite_id="v1", org_id="org-tr", email="mm@x.com", org_name="Örnek Ltd", role="viewer",
        accept_url="https://app.example/x", expires_at=EXPIRES, inviter_name="Ayşe Yılmaz",
    )
    _assert_turkish(tr.body)
    assert "Ayşe Yılmaz sizi Örnek Ltd şirketine" in tr.body and "salt okunur" in tr.body
    assert "Hiçbir şeyi değiştiremez" in tr.body and "istediği zaman kaldırabilir" in tr.body
    en = await outbox_immediate.enqueue_org_invite(
        db, invite_id="v2", org_id="org-en", email="mm@x.com", org_name="Sample Ltd", role="viewer",
        accept_url="https://app.example/x", expires_at=EXPIRES, inviter_name="Ann Lee",
    )
    _assert_english(en.body)
    assert "Ann Lee has invited you" in en.body and "read-only" in en.body and "at any time" in en.body
    # Any other role keeps the plain invitation: no read-only promise it could not keep.
    cfo = await outbox_immediate.enqueue_org_invite(
        db, invite_id="v3", org_id="org-tr", email="mm@x.com", org_name="Örnek Ltd", role="cfo",
        accept_url="https://app.example/x", expires_at=EXPIRES,
    )
    assert "salt okunur" not in cfo.body
