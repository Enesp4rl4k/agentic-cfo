"""What the system could not determine for the month, beyond what each sheet states about itself.

The most useful sheet for an accountant is the list of gaps: rows held at import that nobody has decided, a source
that has not been refreshed, rows a closed month pushed into a later one, a month that is not over. Each is a line with
a count, the sheet to look at and the question to ask. Nothing here is estimated: a gap is counted from the records.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.canonical_transaction import CanonicalTransaction
from app.services import freshness, held_rows
from app.services.musavir_paketi import bicim
from app.services.musavir_paketi.modeller import MAX_ESKIK_SATIRI, Eksik

KAYIT_SAYFASI = "Eksikler ve sorular"
_BEKLEYEN_LISTE = 40
_PARA_BIRIMI_SEBEPLERI = ("currency_unknown", "currency_unreadable")


def _satir_metni(d: dict[str, Any]) -> str:
    kim = d.get("vendor") or d.get("description") or "açıklaması yok"
    tutar = bicim.kur_tutar(int(d["amount_cents"]), d.get("currency") or None) if d.get("amount_cents") is not None else "tutar bilinmiyor"
    tarih = bicim.gun(d["transaction_date"]) if d.get("transaction_date") else "tarih bilinmiyor"
    kaynak = (d.get("source") or {}).get("filename")
    return f"{kim} - {tarih} - {tutar} - sebep: {', '.join(d.get('reason_labels') or ['belirtilmemiş'])}" + (f" (dosya: {kaynak})" if kaynak else "")


def _bu_ay_mi(d: dict[str, Any], ay: str) -> bool:
    return not d.get("transaction_date") or str(d["transaction_date"])[:7] == ay


async def bekleyen_satirlar(db: AsyncSession, org_id: str, ay: str) -> list[Eksik]:
    """Rows held at import (not in any figure) that belong to the month or have no readable date."""
    bekleyen = await held_rows.list_pending(db, org_id)
    if not bekleyen:
        return []
    bu_ay = [d for d in bekleyen if _bu_ay_mi(d, ay)]
    out: list[Eksik] = []
    para_yok = [d for d in bu_ay if not (d.get("currency") or "").strip() or set(d.get("reasons") or []) & set(_PARA_BIRIMI_SEBEPLERI)]
    if para_yok:
        out.append(Eksik(
            "kayit", "Para birimi belirlenemeyen kayıt",
            "Bu kayıtların para birimi okunamadı ya da kayıtlı değil; hiçbir toplama alınmadı ve bir para birimi varsayılmadı.",
            sayi=len(para_yok), sayfa=KAYIT_SAYFASI, soru="Bu kayıtların para birimi nedir?"))
    for d in bu_ay[:_BEKLEYEN_LISTE]:
        out.append(Eksik(
            "kayit", "İçeri alınırken bekletilen satır", _satir_metni(d), sayi=1, para_birimi=(d.get("currency") or None),
            sayfa=KAYIT_SAYFASI, soru="Bu satır doğru mu; hangi tarih, tutar, para birimi ve yöne ait?"))
    if len(bu_ay) > _BEKLEYEN_LISTE:
        out.append(Eksik(
            "kayit", "Bekletilen diğer satırlar", "Yukarıda tek tek yazılanların dışında bu aya ait ya da tarihi okunamayan satırlar da bekliyor.",
            sayi=len(bu_ay) - _BEKLEYEN_LISTE, sayfa=KAYIT_SAYFASI))
    if len(bekleyen) > len(bu_ay):
        out.append(Eksik(
            "kayit", "Başka aylara ait bekleyen satırlar", "Bu aya ait olmayan ama karar bekleyen satırlar var; bu pakete etkisi yok.",
            sayi=len(bekleyen) - len(bu_ay), sayfa=KAYIT_SAYFASI))
    return out


async def sonradan_gelenler(db: AsyncSession, org_id: str, ay: str) -> list[Eksik]:
    """Rows that belong to this month but arrived after it was closed, so they sit in a later month."""
    adet = int((await db.execute(
        select(func.count()).select_from(CanonicalTransaction).where(
            CanonicalTransaction.org_id == org_id, CanonicalTransaction.asil_donem == ay, CanonicalTransaction.corrects_id.is_(None),
        )
    )).scalar() or 0)
    if not adet:
        return []
    return [Eksik(
        "kayit", "Ay kapandıktan sonra gelen kayıt",
        "Bu aya ait olduğu halde ay kapandıktan sonra geldiği için sonraki ayın defterine yazılan kayıtlar var; bu pakete dahil değildir.",
        sayi=adet, sayfa=KAYIT_SAYFASI, soru="Bu kayıtların bu ay için beyanda ya da düzeltmede nasıl ele alınacağı?")]


def ay_bitmedi(ay: str, bugun: date) -> list[Eksik]:
    from app.services.coverage import month_bounds

    _, son = month_bounds(ay)
    if son < bugun:
        return []
    return [Eksik(
        "kayit", "Ay henüz bitmedi", f"{bicim.ay_adi(ay)} ayı {bicim.gun(bugun)} itibarıyla sürüyor; paketteki rakamlar bugüne kadar olanlardır.",
        sayfa="Kapak", soru="Ay bittikten sonra paket yeniden hazırlanmalı mı?")]


async def veri_guncelligi(db: AsyncSession, org_id: str) -> list[dict[str, Any]]:
    """Per source: label, the date it was last refreshed (None = never), its age in days and its state."""
    return await freshness.org_overview_freshness(db, org_id)


def guncel_degil(kaynaklar: list[dict[str, Any]]) -> list[Eksik]:
    out: list[Eksik] = []
    for k in kaynaklar:
        if k["state"] == "stale":
            out.append(Eksik("kaynak", f"Kaynak güncel değil: {k['label']}", f"Son güncelleme {k['age_days']} gün önce.",
                             sayfa="Kapak", soru="Bu kaynağı güncelleyip paketi yeniden hazırlayalım mı?"))
        elif k["state"] == "never":
            out.append(Eksik("kaynak", f"Kaynak hiç güncellenmedi: {k['label']}", "Bu kaynaktan henüz veri alınmadı.", sayfa="Kapak"))
    return out



def sinirla(eksikler: list[Eksik]) -> list[Eksik]:
    """At most `MAX_ESKIK_SATIRI` lines; the cut is itself a line, never a silent truncation."""
    if len(eksikler) <= MAX_ESKIK_SATIRI:
        return eksikler
    kalan = len(eksikler) - (MAX_ESKIK_SATIRI - 1)
    return [*eksikler[: MAX_ESKIK_SATIRI - 1], Eksik("kayit", "Daha fazla eksik var", "Liste sınıra ulaştı; kalan maddeler gösterilmedi.", sayi=kalan)]
