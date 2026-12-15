"""Builds the month-end package for one company: `hazirla` reads, `onizleme` summarises, `excel.yaz` writes.

The preview and the workbook are the same `Paket`, so the row counts and the missing list the owner reads before
downloading are exactly what the file contains.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_now, business_today, now
from app.models.organization import Organization
from app.models.user import User
from app.services.acting_role import acting_role
from app.services.coverage import month_bounds
from app.services.donem_kilidi import kilitli_donemler
from app.services.musavir_paketi import bicim
from app.services.musavir_paketi import eksikler as eksik_modulu
from app.services.musavir_paketi.banka import banka_sayfalari
from app.services.musavir_paketi.kalemler import kalem_sayfalari, son_kayit_zamani
from app.services.musavir_paketi.modeller import (
    METIN,
    SABIT_CUMLE,
    SAYI,
    Eksik,
    Kolon,
    Paket,
    PaketHatasi,
    Sayfa,
)
from app.services.musavir_paketi.takvim import takvim_sayfasi, takvim_yok
from app.services.regional.packs import org_has_tr_pack

_AY = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
SAYFA_EKSIK = eksik_modulu.KAYIT_SAYFASI
_KATEGORI_SIRASI = {"kayit": 0, "banka": 1, "belge": 2, "kalem": 3, "cek": 4, "takvim": 5, "kaynak": 6}
_KATEGORI_ADI = {"kayit": "Kayıt", "banka": "Banka", "belge": "Belge", "kalem": "Açık kalem", "cek": "Çek/senet",
                 "takvim": "Takvim", "kaynak": "Veri kaynağı"}


def ay_dogrula(ay: str, bugun: Any = None) -> str:
    """The month as `YYYY-MM`, or `PaketHatasi` for a malformed or future month."""
    if not isinstance(ay, str) or not _AY.match(ay):
        raise PaketHatasi("Ay 'YYYY-AA' biçiminde olmalı (örnek: 2026-11).")
    bugun = bugun or business_today()
    if ay > f"{bugun.year:04d}-{bugun.month:02d}":
        raise PaketHatasi("Henüz başlamamış bir ay için paket hazırlanamaz.")
    return ay


def _eksik_sayfasi(ay: str, eksikler: list[Eksik]) -> Sayfa:
    ilk, son = month_bounds(ay)
    sayfa = Sayfa(
        ad=SAYFA_EKSIK, baslik="Eksikler ve müşavire sorular",
        dayanak="Sistemin bu ay için belirleyemediği şeyler, kayıtlardan sayılarak yazıldı; hiçbiri tahmin değildir.",
        tarih_araligi=f"{bicim.gun(ilk)} - {bicim.gun(son)}",
        kolonlar=[Kolon("No", SAYI, 6), Kolon("Konu", METIN, 14), Kolon("Başlık", METIN, 42), Kolon("Açıklama", METIN, 80),
                  Kolon("Sayı", SAYI, 8), Kolon("Para birimi", METIN, 12), Kolon("İlgili sayfa", METIN, 22),
                  Kolon("Müşavire soru / yapılacak", METIN, 60)],
        bos_mesaj="Sistem bu ay için bilinen bir eksik tespit etmedi. Bu, her şeyin eksiksiz olduğu anlamına gelmez; yalnızca "
                  "sistemin görebildiği bir boşluk yok demektir.",
    )
    sirali = sorted(eksikler, key=lambda e: (_KATEGORI_SIRASI.get(e.kategori, 99), e.baslik, e.para_birimi or "", e.aciklama))
    for no, e in enumerate(sirali, start=1):
        sayfa.satirlar.append([no, _KATEGORI_ADI.get(e.kategori, e.kategori), e.baslik, e.aciklama, "" if e.sayi is None else e.sayi,
                               e.para_birimi or "", e.sayfa or "", e.soru or ""])
    return sayfa


def _kapak(org: Organization, user: User, rol: str | None, ay: str, kilitli: bool, olusturuldu: datetime,
           guncellik: list[tuple[str, str]], sayfalar: list[Sayfa], eksik_sayisi: int) -> Sayfa:
    ilk, son = month_bounds(ay)
    zaman = olusturuldu.astimezone(business_now().tzinfo)
    sayfa = Sayfa(
        ad="Kapak", baslik="Müşavir aylık paketi",
        dayanak="Tiphys'te kayıtlı veriler; bu sayfa paketin ne olduğunu, ne zaman ve neyden hazırlandığını söyler.",
        tarih_araligi=f"{bicim.gun(ilk)} - {bicim.gun(son)}",
        kolonlar=[Kolon("Alan", METIN, 30), Kolon("Değer", METIN, 90)],
    )
    satirlar: list[list[Any]] = [
        ["Şirket", org.legal_title or org.name],
        ["Vergi kimlik no", org.vkn or "bilinmiyor"],
        ["Dönem", f"{bicim.ay_adi(ay)} ({bicim.gun(ilk)} - {bicim.gun(son)})"],
        ["Dönem durumu", "Mali müşavir tarafından kapatılmış" if kilitli else "Kapatılmamış"],
        ["Hazırlandığı an", zaman.strftime("%d.%m.%Y %H:%M") + " (İstanbul saati)"],
        ["Hazırlayan", f"{user.full_name or user.email} ({rol or 'rol bilinmiyor'})"],
        ["Eksikler", f"{eksik_sayisi} madde; 'Eksikler ve sorular' sayfasına bakın." if eksik_sayisi
         else "Sistemin bildiği bir eksik yok (bu eksiksizlik anlamına gelmez)."],
    ]
    satirlar += [[f"Veri güncelliği: {ad}", durum] for ad, durum in guncellik]
    satirlar += [[f"Sayfa: {s.ad}", f"{len(s.satirlar)} satır" if s.satirlar else "satır yok"] for s in sayfalar]
    satirlar.append(["Önemli", SABIT_CUMLE])
    sayfa.satirlar = satirlar
    return sayfa


def _guncellik_satirlari(kaynaklar: list[dict[str, Any]], son_kalem: datetime | None) -> list[tuple[str, str]]:
    adlar = {"fresh": "güncel", "aging": "eskiyor", "stale": "eski", "never": "hiç güncellenmedi", "unknown": "bilinmiyor"}
    out: list[tuple[str, str]] = []
    for k in kaynaklar:
        zaman = bicim.gun(k["as_of"]) if k["as_of"] else "bilinmiyor"
        gun = f", {k['age_days']} gün önce" if k["age_days"] is not None else ""
        ek = f" - {k['detail']}" if k.get("detail") else ""
        out.append((k["label"], f"{zaman} ({adlar.get(k['state'], k['state'])}{gun}){ek}"))
    out.append(("Açık alacak/borç kayıtları", f"en son kayıt {bicim.gun(son_kalem)}" if son_kalem else "kayıt yok"))
    return out


async def hazirla(db: AsyncSession, user: User, ay: str) -> Paket:
    """The package of month `ay` for the organisation the user is acting in. Reads only; writes nothing."""
    if not user.org_id:
        raise PaketHatasi("Bu işlem için bir şirket gerekli.", status=400)
    org_id = str(user.org_id)
    org = await db.get(Organization, org_id)
    if org is None:
        raise PaketHatasi("Şirket bulunamadı.", status=404)
    bugun = business_today()
    ay = ay_dogrula(ay, bugun)
    banka = await banka_sayfalari(db, org_id, ay)
    kalem = await kalem_sayfalari(db, org_id, ay)
    takvim, takvim_eksik = takvim_sayfasi(ay) if org_has_tr_pack(org) else takvim_yok(ay)
    kaynaklar = await eksik_modulu.veri_guncelligi(db, org_id)
    eksikler: list[Eksik] = [
        *banka.eksikler, *kalem.eksikler, *takvim_eksik,
        *await eksik_modulu.bekleyen_satirlar(db, org_id, ay), *await eksik_modulu.sonradan_gelenler(db, org_id, ay),
        *eksik_modulu.ay_bitmedi(ay, bugun), *eksik_modulu.guncel_degil(kaynaklar),
    ]
    eksikler = eksik_modulu.sinirla(eksikler)
    eksik_sayfa = _eksik_sayfasi(ay, eksikler)
    govde = [banka.ozet, banka.hareketler, kalem.yas, kalem.alacak, kalem.borc, kalem.cek, takvim]
    kilitli = ay in await kilitli_donemler(db, org_id)
    olusturuldu = now()
    kapak = _kapak(org, user, await acting_role(db, user), ay, kilitli, olusturuldu,
                   _guncellik_satirlari(kaynaklar, await son_kayit_zamani(db, org_id)), [eksik_sayfa, *govde], len(eksikler))
    return Paket(ay=ay, kapak={"sirket": org.legal_title or org.name, "kilitli": kilitli}, sayfalar=[kapak, eksik_sayfa, *govde],
                 eksikler=eksikler, olusturuldu=olusturuldu)


def onizleme(paket: Paket) -> dict[str, Any]:
    """What the screen shows before the download: the sheets with their row counts and the missing list."""
    return {
        "ay": paket.ay,
        "olusturuldu": paket.olusturuldu.isoformat(),
        "sirket": paket.kapak["sirket"],
        "donem_kapali": paket.kapak["kilitli"],
        "sabit_cumle": SABIT_CUMLE,
        "sayfalar": [
            {"ad": s.ad, "baslik": s.baslik, "satir_sayisi": len(s.satirlar), "dayanak": s.dayanak, "tarih_araligi": s.tarih_araligi,
             "bos": not s.satirlar and s.bos_mesaj is not None, "bos_mesaj": s.bos_mesaj if not s.satirlar else None}
            for s in paket.sayfalar if s.ad != "Kapak"
        ],
        "eksikler": [e.as_dict() for e in paket.eksikler],
    }
