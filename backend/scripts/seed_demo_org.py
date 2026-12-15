"""
Türkçe pilot demosu: "Örnek Ticaret A.Ş." (tr-TR, TRY) — ana ekranları dolduran TEK yol.

Ne üretir (hepsi gerçek yoldan; elle yazılmış sonuç yok):
  * şirket: tr-TR / TRY / Türkiye paketi (`org_provisioning.regional_defaults("TR")`) ve bir sahip kullanıcı;
  * iki banka ekstresi (TL vadesiz + USD döviz): `demo/ornek_sirket/` ile aynı üretici (`demo_ornek_ekstre`),
    çalışma tarihine göre YERİNDE üretilir, `ingest.ekle` kapısından ve `run_cfo_analysis`'ten geçer →
    /baglan "son yüklemeler", nakit rotası, bekleyen kayıtlar, ekstre bakiye kanıtı;
  * açık alacak/borç faturaları (TRY + bir USD ihracat alacağı): /bu-hafta, nakit rotası, takvim;
  * çek-senet kayıtları (sahibin beyanı): /cek-senet, /bu-hafta çek satırı, nakit rotası; her biri bir
    karar kaydı bırakır: /kararlar.

Neyi üretmez: Logo CSV'sinin LLM'li C-suite analizi (o, `scripts/demo_prefill.py` ile golden/konuk demosu için).
Bu betik DEMO_MODE gerektirmez; kendi şirketini kurar, golden org'a (`demo-golden`) dokunmaz.

Tekrar çalıştırmak güvenlidir: bulunan kayıt tekrar eklenmez. Çalıştırma (SQLite, yerel):
  cd backend
  USE_SQLITE=true DEMO_SAHIP_PAROLA='<en az 12 karakter>' python scripts/seed_demo_org.py --sahip sahip@ornek-ticaret.com
Ayrıntı: README.demo.md ("Türkçe pilot demosu").
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

# Add backend directory to sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import business_today
from app.database import get_session_factory
from app.models.open_item import OpenItem
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.services.auth import hash_password
from app.services.base_currency import confirm_base_currency
from app.services.cek_senet import CHEQUE, INSTRUMENTS, NOTE, create_entry
from app.services.demo_nakit import ekstreleri_yukle
from app.services.demo_ornek_ekstre import (
    IHRACAT,
    MUSTERILER,
    SIRKET,
    TEDARIKCILER,
)
from app.services.org_membership import ensure_membership
from app.services.org_provisioning import regional_defaults

DEMO_ORG_SLUG = "ornek-ticaret-ornek-sirket"   # `demo-` öneki konuklara ayrılmıştır
PAROLA_ORTAM_ADI = "DEMO_SAHIP_PAROLA"
SAHIP_ADI = "Örnek Sahip"
MIN_PAROLA = 12

# (yön, karşı taraf, belge no, tutar kuruş, para birimi, düzenleme günü, vade günü) — günler bugüne göre.
# Tutarlar ve adlar uydurmadır (bkz. demo_ornek_ekstre: kurgusal şirket); bir vadesi geçmiş alacak bilerek var.
FATURALAR: tuple[tuple[str, str, str, int, str, int, int], ...] = (
    ("receivable", MUSTERILER[0], "DEMO-FTR-2026-0412", 184_500_00, "TRY", -40, 5),
    ("receivable", MUSTERILER[1], "DEMO-FTR-2026-0398", 96_250_00, "TRY", -55, -10),
    ("receivable", MUSTERILER[2], "DEMO-FTR-2026-0431", 312_000_00, "TRY", -9, 21),
    ("receivable", IHRACAT[0], "DEMO-IHR-2026-0017", 12_400_00, "USD", -14, 18),
    ("payable", TEDARIKCILER[1], "DEMO-ALIS-2026-1187", 228_400_00, "TRY", -26, 4),
    ("payable", TEDARIKCILER[0], "DEMO-ALIS-2026-1203", 41_900_00, "TRY", -21, 9),
    ("payable", TEDARIKCILER[2], "DEMO-ALIS-2026-1219", 67_300_00, "TRY", -12, 16),
    ("payable", TEDARIKCILER[3], "DEMO-ALIS-2026-1196", 8_750_00, "TRY", -30, 2),
)

# (tür, yön, karşı taraf, tutar kuruş, vade günü, banka, no) — sahibin beyanı olarak girilir.
CEK_SENETLER: tuple[tuple[str, str, str, int, int, str, str], ...] = (
    (CHEQUE, "receivable", MUSTERILER[3], 150_000_00, 12, "Örnek Bank A.Ş.", "ÇK-104455"),
    (CHEQUE, "payable", TEDARIKCILER[4], 35_000_00, 7, "Örnek Bank A.Ş.", "ÇK-208871"),
    (NOTE, "payable", TEDARIKCILER[1], 120_000_00, 40, "Örnek Bank A.Ş.", "SN-0093"),
)


class SeedHatasi(RuntimeError):
    """Sahip kullanıcı kurulamadı: sessizce geçilmez, betik açık cümleyle durur."""


async def _ensure_org(db: AsyncSession) -> tuple[Organization, bool]:
    org = (await db.execute(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))).scalar_one_or_none()
    if org is not None:
        return org, False
    org = Organization(name=SIRKET, slug=DEMO_ORG_SLUG, legal_title=SIRKET,
                       description="Türkçe pilot demosu — scripts/seed_demo_org.py üretir.", **regional_defaults("TR"))
    db.add(org)
    await db.flush()
    return org, True


async def _ensure_owner(db: AsyncSession, org: Organization, email: str, parola: str | None) -> User:
    """Sahip: kayıtlı kullanıcı bu şirkete bağlanır; yoksa (parola ortamdan gelir) oluşturulur. Parola yazdırılmaz."""
    user = (await db.execute(select(User).where(User.email == email.strip().lower()))).scalar_one_or_none()
    if user is None:
        if not parola or len(parola) < MIN_PAROLA:
            raise SeedHatasi(f"Sahip kullanıcı yok; oluşturmak için {PAROLA_ORTAM_ADI} ortam değişkenine en az {MIN_PAROLA} karakterlik bir parola yazın.")
        user = User(email=email, hashed_password=hash_password(parola), full_name=SAHIP_ADI, is_active=True,
                    email_verified_at=datetime.now(UTC))
        db.add(user)
        await db.flush()
    user.org_id = str(org.id)
    user.role = UserRole.OWNER.value
    await ensure_membership(db, user_id=str(user.id), org_id=str(org.id), role=UserRole.OWNER.value)
    return user


async def _ensure_base_currency(db: AsyncSession, org: Organization, owner_id: str) -> bool:
    """Şirket para birimi (TRY) sahibin onayıyla, API'nin kullandığı AYNI işlevle onaylanır (karar kaydı bırakır):
    demo nakit radarını gösterir, "para birimini onayla" istemini değil. Zaten onaylıysa dokunmaz."""
    if org.base_currency_confirmed_at is not None:
        return False
    await confirm_base_currency(db, org, user_id=owner_id, currency="TRY")
    return True


async def _ensure_invoices(db: AsyncSession, org_id: str, bugun: date) -> int:
    """Açık alacak/borç faturaları; belge no'su bulunan eklenmez. Eklenen sayısı döner."""
    added = 0
    for yon, taraf, belge, tutar, para, duzenleme, vade in FATURALAR:
        found = await db.scalar(select(OpenItem.id).where(OpenItem.org_id == org_id, OpenItem.document_id == belge))
        if found is not None:
            continue
        db.add(OpenItem(
            org_id=org_id, direction=yon, instrument="invoice", document_id=belge, counterparty=taraf,
            description=f"Fatura {belge}", amount_cents=tutar, paid_cents=0, currency=para,
            issue_date=bugun + timedelta(days=duzenleme), due_date=bugun + timedelta(days=vade), status="open",
        ))
        added += 1
    await db.flush()
    return added


async def _ensure_cek_senet(db: AsyncSession, org_id: str, owner_id: str, bugun: date) -> int:
    """Çek/senet beyanları (her biri bir karar kaydı bırakır). Şirkette zaten çek/senet varsa hiçbiri eklenmez."""
    var = await db.scalar(select(OpenItem.id).where(OpenItem.org_id == org_id, OpenItem.instrument.in_(INSTRUMENTS)).limit(1))
    if var is not None:
        return 0
    for tur, yon, taraf, tutar, vade, banka, no in CEK_SENETLER:
        await create_entry(
            db, org_id=org_id, user_id=owner_id, instrument=tur, direction=yon, counterparty=taraf,
            amount_cents=tutar, currency="TRY", due_date=bugun + timedelta(days=vade), today=bugun, bank=banka, number=no,
        )
    return len(CEK_SENETLER)


async def seed(
    factory: async_sessionmaker[AsyncSession] | None = None, *, owner_email: str, owner_password: str | None = None,
    bitis: date | None = None,
) -> dict[str, Any]:
    """Demo şirketini kur (ya da eksiğini tamamla). Aynı çağrı ikinci kez hiçbir şeyi çoğaltmaz.

    `factory`: yazılacak oturum fabrikası (varsayılan uygulamanınki). `bitis`: ekstrelerin son günü (varsayılan: dün,
    İstanbul takvimi) — ekstreler bu güne göre üretilir, bakiye "güncel" görünür.
    """
    bugun = business_today()
    async with (factory or get_session_factory())() as db:
        org, created = await _ensure_org(db)
        org_id = str(org.id)
        owner = await _ensure_owner(db, org, owner_email, owner_password)
        owner_id, owner_mail = str(owner.id), str(owner.email)   # read now: the upload path expires loaded rows
        await db.commit()
        currency_confirmed = await _ensure_base_currency(db, org, owner_id)
        nakit = await ekstreleri_yukle(db, org_id, bitis=bitis or bugun - timedelta(days=1))
        invoices = await _ensure_invoices(db, org_id, bugun)
        cek = await _ensure_cek_senet(db, org_id, owner_id, bugun)
        await db.commit()
        return {"org_id": org_id, "slug": DEMO_ORG_SLUG, "created": created, "owner_email": owner_mail,
                "currency_confirmed": currency_confirmed, "statements": nakit, "invoices_added": invoices, "cek_senet_added": cek}


def _ozet_yaz(out: dict[str, Any]) -> None:
    print(f"[OK] {SIRKET} hazır (tr-TR / TRY). Şirket: {out['org_id']}")
    print(f"     ekstre bekleyen kayıt: {out['statements'].get('bekleyen_kayit')}; "
          f"eklenen fatura: {out['invoices_added']}; eklenen çek/senet: {out['cek_senet_added']}")
    print(f"     Giriş: {out['owner_email']} — ekranlar: /bu-hafta /baglan /nakit-radari /cek-senet /takvim /kararlar")


def main() -> int:
    ap = argparse.ArgumentParser(description="Türkçe pilot demosu: Örnek Ticaret A.Ş.")
    ap.add_argument("--sahip", required=True, help="Sahip e-postası (kayıtlıysa şirkete bağlanır; değilse oluşturulur)")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:  # pragma: no cover - exotic stdio
        pass
    try:
        out = asyncio.run(seed(owner_email=args.sahip, owner_password=os.environ.get(PAROLA_ORTAM_ADI)))
    except SeedHatasi as exc:
        print(f"[HATA] {exc}")
        return 1
    _ozet_yaz(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
