"""Open receivables and payables as of the month end, with ageing, and the cheques and notes of the month.

"As of the month end" is rebuilt, not read off today's balance: an item counts if it was issued by then, and what was
still owed on it is its amount less the CONFIRMED bank matches dated on or before that day (`paid_cents` is exactly
the sum of confirmed matches, `reconciliation.settle_from_matches`). A match a person has not confirmed does not
reduce it. Ageing is the days past the due date at the month end. Every figure is per currency: nothing here adds
amounts of different currencies, and a currency is never assumed.

Cheques and notes are open items too; they have their own sheet and are left out of the receivable/payable sheets so
no amount is listed twice.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_today
from app.core.currency_totals import normalise
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.services.cek_senet import (
    DUE_TODAY,
    ID_PREFIX,
    INSTRUMENTS,
    MATCHED,
    NO_DUE_DATE,
    NOT_DUE,
    OVERDUE_UNMATCHED,
    status_of,
)
from app.services.coverage import month_bounds
from app.services.musavir_paketi import bicim
from app.services.musavir_paketi.modeller import (
    MAX_KALEM_SATIRI,
    METIN,
    PARA,
    SAYI,
    TARIH,
    Eksik,
    Kolon,
    PaketHatasi,
    Sayfa,
)

SAYFA_YAS = "Yaşlandırma özeti"
SAYFA_ALACAK = "Açık alacaklar"
SAYFA_BORC = "Açık borçlar"
SAYFA_CEK = "Çek-senet"

VADE_YOK = "Vade tarihi yok"
YAS_DILIMLERI = ("Vadesi gelmemiş", "1-30 gün gecikmiş", "31-60 gün gecikmiş", "61-90 gün gecikmiş",
                 "90 günden fazla gecikmiş", VADE_YOK)

_CEK_DURUM = {
    MATCHED: "Banka hareketiyle kapandı",
    NOT_DUE: "Açık, vadesi gelmemiş",
    DUE_TODAY: "Açık, vadesi ay sonu",
    OVERDUE_UNMATCHED: "Açık, vadesi geçmiş; banka karşılığı bulunamadı",
    NO_DUE_DATE: "Açık, vade tarihi yok",
}


def yas_dilimi(vade: date | None, ay_sonu: date) -> str:
    """The ageing bucket of an item at the month end: a due date after or on that day has not fallen due."""
    if vade is None:
        return VADE_YOK
    gec = (ay_sonu - vade).days
    if gec <= 0:
        return YAS_DILIMLERI[0]
    if gec <= 30:
        return YAS_DILIMLERI[1]
    if gec <= 60:
        return YAS_DILIMLERI[2]
    return YAS_DILIMLERI[3] if gec <= 90 else YAS_DILIMLERI[4]


@dataclass
class Kalem:
    item: OpenItem
    odenen: int          # confirmed matches dated by the month end
    kalan: int           # what was still owed on that day
    bu_ay_odenen: int    # confirmed matches dated inside the month
    bekleyen_eslesme: bool
    kapanma_tarihi: date | None


@dataclass
class KalemSonucu:
    yas: Sayfa
    alacak: Sayfa
    borc: Sayfa
    cek: Sayfa
    eksikler: list[Eksik] = field(default_factory=list)
    satir_sayisi: int = 0


async def _oku(db: AsyncSession, org_id: str, ilk: date, son: date) -> list[Kalem]:
    items = (await db.execute(
        select(OpenItem).where(OpenItem.org_id == org_id, OpenItem.issue_date <= son)
        .order_by(OpenItem.due_date.is_(None), OpenItem.due_date, OpenItem.issue_date, OpenItem.id)
        .limit(MAX_KALEM_SATIRI + 1)
    )).scalars().all()
    if len(items) > MAX_KALEM_SATIRI:
        raise PaketHatasi(
            f"Ay sonunda {MAX_KALEM_SATIRI:,} kalemden fazla açık ve kapanmış belge var; paket bu büyüklükte hazırlanamaz."
            .replace(",", "."), status=413)
    odenen: dict[str, int] = defaultdict(int)
    bu_ay: dict[str, int] = defaultdict(int)
    son_gun: dict[str, date] = {}
    bekleyen: set[str] = set()
    for item_id, durum, gun, tutar in (await db.execute(
        select(OpenItemMatch.open_item_id, OpenItemMatch.status, OpenItemMatch.matched_on, OpenItemMatch.amount_cents)
        .where(OpenItemMatch.org_id == org_id, OpenItemMatch.status.in_(("confirmed", "proposed")))
    )).all():
        if durum == "proposed":
            bekleyen.add(item_id)
        elif gun <= son:
            odenen[item_id] += tutar
            son_gun[item_id] = max(gun, son_gun.get(item_id, gun))
            if gun >= ilk:
                bu_ay[item_id] += tutar
    return [
        Kalem(i, odenen[i.id], i.amount_cents - odenen[i.id], bu_ay[i.id], i.id in bekleyen, son_gun.get(i.id))
        for i in items
    ]


def _sayfa(ad: str, baslik: str, dayanak: str, aralik: str, kolonlar: list[Kolon], bos: str) -> Sayfa:
    return Sayfa(ad=ad, baslik=baslik, dayanak=dayanak, tarih_araligi=aralik, kolonlar=kolonlar, bos_mesaj=bos)


def _detay_kolonlari() -> list[Kolon]:
    return [Kolon("Karşı taraf", METIN, 32), Kolon("Belge no", METIN, 26), Kolon("Düzenleme tarihi", TARIH, 14),
            Kolon("Vade tarihi", TARIH, 14), Kolon("Para birimi", METIN, 10), Kolon("Belge tutarı", PARA, 16),
            Kolon("Ay sonuna kadar ödenen", PARA, 18), Kolon("Ay sonu kalan", PARA, 16),
            Kolon("Gecikme (gün)", SAYI, 12), Kolon("Yaş dilimi", METIN, 24), Kolon("Not", METIN, 40)]


def _detay(k: Kalem, son: date) -> list[Any]:
    vade = k.item.due_date
    gec = (son - vade).days if vade and vade < son else (0 if vade else None)
    not_ = k.item.payment_note or ("Onaylanmamış banka eşleşme önerisi var" if k.bekleyen_eslesme else "")
    return [k.item.counterparty or None, k.item.document_id, k.item.issue_date, vade, normalise(k.item.currency) or None,
            k.item.amount_cents, k.odenen, k.kalan, gec, yas_dilimi(vade, son), not_]


async def kalem_sayfalari(db: AsyncSession, org_id: str, ay: str) -> KalemSonucu:
    ilk, ay_sonu = month_bounds(ay)
    # A month that is not over yet is read as of today: a due date still ahead is not "overdue", and a payment that
    # has not happened yet is not counted. Its "month end" figures are the figures as of that day (the range line says so).
    son = min(ay_sonu, business_today())
    aralik = f"{bicim.gun(ilk)} - {bicim.gun(ay_sonu)} (durum {bicim.gun(son)} itibarıyla" + ("" if son == ay_sonu else "; ay henüz bitmedi") + ")"
    dayanak = (f"Belge tarihi {bicim.gun(son)} ve öncesi olan kalemler; ay sonundaki kalan tutar = belge tutarı - onaylı banka "
               "eşleşmeleri (ay sonuna kadar). Çek ve senetler ayrı sayfadadır. Para birimleri toplanmaz.")
    kalemler = await _oku(db, org_id, ilk, son)
    s = KalemSonucu(
        yas=_sayfa(SAYFA_YAS, "Yaşlandırma özeti (yön, para birimi ve yaş dilimi başına)", dayanak, aralik,
                   [Kolon("Yön", METIN, 14), Kolon("Para birimi", METIN, 12), Kolon("Yaş dilimi", METIN, 28),
                    Kolon("Kalem sayısı", SAYI, 12), Kolon("Tutar", PARA, 18)],
                   "Ay sonunda açık alacak ya da borç kalemi yok."),
        alacak=_sayfa(SAYFA_ALACAK, "Ay sonu açık alacaklar", dayanak, aralik, _detay_kolonlari(), "Ay sonunda açık alacak kalemi yok."),
        borc=_sayfa(SAYFA_BORC, "Ay sonu açık borçlar", dayanak, aralik, _detay_kolonlari(), "Ay sonunda açık borç kalemi yok."),
        cek=_sayfa(SAYFA_CEK, "Çek ve senetler", "Ay sonuna kadar düzenlenmiş çek ve senetler; verilen = ödenecek, alınan = tahsil edilecek. "
                   "'Sahibin beyanı' olanları şirket kendisi girdi, banka doğrulamadı. Para birimleri toplanmaz.", aralik,
                   [Kolon("Tür", METIN, 10), Kolon("Yön", METIN, 10), Kolon("Karşı taraf", METIN, 30),
                    Kolon("Banka / numara", METIN, 30), Kolon("Para birimi", METIN, 10), Kolon("Tutar", PARA, 16),
                    Kolon("Ay sonu kalan", PARA, 16), Kolon("Vade tarihi", TARIH, 14), Kolon("Ay sonu durumu", METIN, 40),
                    Kolon("Kapanma tarihi", TARIH, 14), Kolon("Kaynak", METIN, 18)],
                   "Bu ay için kayıtlı çek ya da senet yok."),
    )
    toplam: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0])
    cek_toplam: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    vadesiz: dict[tuple[str, str], int] = defaultdict(int)
    for k in kalemler:
        kod = normalise(k.item.currency)
        yon = "alacak" if k.item.direction == "receivable" else "borç"
        if k.item.instrument in INSTRUMENTS:
            _cek_satiri(s, k, son, ilk, cek_toplam, kod)
            continue
        if k.kalan <= 0:
            continue
        hedef = s.alacak if yon == "alacak" else s.borc
        hedef.satirlar.append(_detay(k, son))
        dilim = yas_dilimi(k.item.due_date, son)
        slot = toplam[(yon, kod, dilim)]
        slot[0] += 1
        slot[1] += k.kalan
        if k.item.due_date is None:
            vadesiz[(yon, kod)] += 1
    s.satir_sayisi = len(s.alacak.satirlar) + len(s.borc.satirlar) + len(s.cek.satirlar)
    _yas_satirlari(s, toplam)
    for (yon, kod), (adet, tutar) in sorted(cek_toplam.items()):
        s.cek.notlar.append(f"{'Verilen' if yon == 'payable' else 'Alınan'} açık çek/senet: {adet} adet, {bicim.kur_tutar(tutar, kod or None)}")
    _kalem_eksikleri(s, kalemler, son, vadesiz)
    return s


def _cek_satiri(s: KalemSonucu, k: Kalem, son: date, ilk: date, toplam: dict[tuple[str, str], list[int]], kod: str) -> None:
    kapandi = k.kalan <= 0
    if kapandi and k.bu_ay_odenen <= 0:
        return  # closed before this month: not this package's business
    durum = status_of(k.item, son, kapandi)
    s.cek.satirlar.append([
        "Çek" if k.item.instrument == "cheque" else "Senet", "Verilen" if k.item.direction == "payable" else "Alınan",
        k.item.counterparty or None, k.item.description or "", kod or None, k.item.amount_cents, max(0, k.kalan),
        k.item.due_date, _CEK_DURUM[durum], k.kapanma_tarihi if kapandi else "",
        "Sahibin beyanı" if k.item.document_id.startswith(ID_PREFIX) else "Belgeden",
    ])
    if not kapandi:
        slot = toplam[(k.item.direction, kod)]
        slot[0] += 1
        slot[1] += k.kalan


def _yas_satirlari(s: KalemSonucu, toplam: dict[tuple[str, str, str], list[int]]) -> None:
    gruplar = sorted({(yon, kod) for yon, kod, _ in toplam})
    for yon, kod in gruplar:
        genel = [0, 0]
        for dilim in YAS_DILIMLERI:
            adet, tutar = toplam.get((yon, kod, dilim), [0, 0])
            if adet:
                s.yas.satirlar.append(["Alacak" if yon == "alacak" else "Borç", kod or None, dilim, adet, tutar])
            genel[0] += adet
            genel[1] += tutar
        s.yas.satirlar.append(["Alacak" if yon == "alacak" else "Borç", kod or None, "Toplam", genel[0], genel[1]])


def _kalem_eksikleri(s: KalemSonucu, kalemler: list[Kalem], son: date, vadesiz: dict[tuple[str, str], int]) -> None:
    for (yon, kod), adet in sorted(vadesiz.items()):
        s.eksikler.append(Eksik(
            "kalem", f"Vade tarihi olmayan açık {yon}", "Belge güvenilir bir vade tarihi vermedi; bu kalemler 'Vade tarihi yok' diliminde.",
            sayi=adet, para_birimi=kod or None, sayfa=SAYFA_YAS, soru="Bu kalemlerin vadesi nedir?"))
    acik = [k for k in kalemler if k.kalan > 0]
    bekleyen = sum(1 for k in acik if k.bekleyen_eslesme and k.item.instrument not in INSTRUMENTS)
    if bekleyen:
        s.eksikler.append(Eksik(
            "kalem", "Onaylanmamış banka eşleşmesi olan açık kalem",
            "Bu kalemler için sistem bir banka hareketi önerdi ama kimse onaylamadı; kalan tutardan düşülmedi.",
            sayi=bekleyen, sayfa=SAYFA_ALACAK, soru="Bu kalemler ödendi mi?"))
    taksit = sum(1 for k in acik if k.item.payment_note and k.item.instrument not in INSTRUMENTS)
    if taksit:
        s.eksikler.append(Eksik(
            "kalem", "Ödeme koşulu tek vade tarihine sığmayan kalem",
            "Belgenin ödeme notu (ör. kısmi peşin, kısmi vadeli) tek bir vade tarihiyle gösterilemedi; Not sütununa yazıldı.",
            sayi=taksit, sayfa=SAYFA_ALACAK, soru="Bu kalemlerin gerçek ödeme planı nedir?"))
    gec_giren = sum(1 for k in acik if k.item.created_at is not None and k.item.created_at.date() > son)
    if gec_giren:
        s.eksikler.append(Eksik(
            "kalem", "Ay sonundan sonra kaydedilen kalem",
            "Bu kalemler ay sonunda henüz sistemde yoktu; belge tarihleri nedeniyle ay sonu durumuna dahil edildi.",
            sayi=gec_giren, sayfa=SAYFA_ALACAK, soru="Bu kalemler ay sonunda gerçekten açık mıydı?"))
    cek_vadesiz = sum(1 for k in acik if k.item.instrument in INSTRUMENTS and k.item.due_date is None)
    cek_gec = sum(1 for k in acik if k.item.instrument in INSTRUMENTS and k.item.due_date and k.item.due_date < son)
    if cek_vadesiz:
        s.eksikler.append(Eksik("cek", "Vade tarihi olmayan çek/senet", "Vadesi bilinmeyen açık çek ya da senet var.",
                                sayi=cek_vadesiz, sayfa=SAYFA_CEK, soru="Bu çek/senetlerin vadesi nedir?"))
    if cek_gec:
        s.eksikler.append(Eksik(
            "cek", "Vadesi geçmiş, banka karşılığı bulunamayan çek/senet",
            "Vadesi ay sonundan önce olan ve onaylı bir banka hareketiyle kapanmamış çek ya da senet.",
            sayi=cek_gec, sayfa=SAYFA_CEK, soru="Bu çek/senetler tahsil edildi/ödendi mi, karşılığı hangi banka hareketi?"))


async def son_kayit_zamani(db: AsyncSession, org_id: str) -> datetime | None:
    """When the newest open item was recorded: the as-of of the receivable/payable data."""
    return (await db.execute(select(func.max(OpenItem.created_at)).where(OpenItem.org_id == org_id))).scalar_one_or_none()
