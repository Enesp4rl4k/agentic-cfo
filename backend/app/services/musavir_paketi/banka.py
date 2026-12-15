"""Bank movements of the month per account and currency, and the balances the statements prove around them.

What is a bank movement here: a ledger row whose basis is cash, in the month it is booked in (the ledger's own month
rule, `ledger.month_of`). Rows a person has not yet decided (`possible_duplicate`) are not listed and are named in
the missing list. A closed-month correction row is not money and is not read.

Opening and closing balances are stated only when a balance-proven statement of that account reaches the day
(`kapanis_bakiyesi`); otherwise the cell says "bilinmiyor" and the missing list says why. Nothing is carried over from
another account and nothing is estimated. Where both balances are known the sheet checks that opening plus the
month's movements equals the closing, and says so either way.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import normalise, totals_by_currency
from app.models.analysis_job import AnalysisJob
from app.models.canonical_transaction import CanonicalTransaction, money_rows
from app.models.open_item_match import OpenItemMatch
from app.services.bank_accounts import account_groups
from app.services.coverage import month_bounds
from app.services.musavir_paketi import bicim
from app.services.musavir_paketi.modeller import (
    BILINMIYOR,
    MAX_BANKA_SATIRI,
    METIN,
    PARA,
    SAYI,
    TARIH,
    Eksik,
    Kolon,
    PaketHatasi,
    Sayfa,
)
from app.services.own_transfers import confirmed_leg_ids
from app.services.statement_account import mask

HESAP_BELIRSIZ = "Hesap belirlenemedi"
SAYFA_OZET = "Banka özeti"
SAYFA_HAREKET = "Banka hareketleri"


@dataclass
class Hesap:
    """One bank account the proven statements resolve to: its jobs, its balances by day, its covered spans."""

    etiket: str
    isler: set[str]
    belirsiz: bool
    gunluk: dict[str, int] = field(default_factory=dict)
    kapsam: list[dict[str, Any]] = field(default_factory=list)


def kapanis_bakiyesi(hesap: Hesap, gun: date) -> int | None:
    """The balance the account ends `gun` on, in cents, only if a proven statement reaches that day; else None.

    The latest day at or before `gun` that a statement states a balance for gives it, provided a statement's span
    contains `gun` (so no movement is missing between them), or a later statement opens on that very balance.
    With no balance at or before `gun`, a statement that begins the next day states what it opened on.
    """
    iso = gun.isoformat()
    known = sorted(d for d in hesap.gunluk if d <= iso)
    if known:
        bakiye = hesap.gunluk[known[-1]]
        for e in hesap.kapsam:
            if str(e["start"]) <= iso <= str(e["end"]):
                return bakiye
            if str(e["start"]) > iso and e.get("opening_cents") is not None and int(e["opening_cents"]) == bakiye:
                return bakiye
        return None
    sonraki = (gun + timedelta(days=1)).isoformat()
    for e in hesap.kapsam:
        if str(e["start"]) == sonraki and e.get("opening_cents") is not None:
            return int(e["opening_cents"])
    return None


async def _hesaplar(db: AsyncSession, org_id: str) -> dict[str, Hesap]:
    """job id -> its account, for the proven statements of the company."""
    gruplar = await account_groups(db, org_id)
    job_ids = {j for g in gruplar for j in g["job_ids"]}
    metalar: dict[str, dict[str, Any]] = {}
    if job_ids:
        for job_id, meta in (await db.execute(
            select(AnalysisJob.id, AnalysisJob.result_metadata).where(AnalysisJob.id.in_(job_ids))
        )).all():
            metalar[job_id] = meta or {}
    out: dict[str, Hesap] = {}
    for g in gruplar:
        kimlik = mask(g["identity"])
        etiket = f"{g['name']} ({kimlik})" if kimlik else str(g["name"])
        hesap = Hesap(etiket=etiket, isler=set(g["job_ids"]), belirsiz=not g["known"])
        for job_id in g["job_ids"]:
            meta = metalar.get(job_id, {})
            hesap.gunluk.update({str(d): int(b) for d, b in ((meta.get("balance_proof") or {}).get("points") or {}).items()})
            if meta.get("statement_extent"):
                hesap.kapsam.append(meta["statement_extent"])
        for job_id in g["job_ids"]:
            out[job_id] = hesap
    return out


def _gunluk_sinir(ay: str) -> tuple[datetime, datetime]:
    ilk, son = month_bounds(ay)
    return (datetime(ilk.year, ilk.month, ilk.day, tzinfo=UTC),
            datetime(son.year, son.month, son.day, tzinfo=UTC) + timedelta(days=1))


async def _eslesmeler(db: AsyncSession, org_id: str) -> dict[str, str]:
    """ledger row id -> `confirmed` or `proposed`, for the rows that pay (or may pay) an invoice."""
    out: dict[str, str] = {}
    for row_id, durum in (await db.execute(
        select(OpenItemMatch.ledger_row_id, OpenItemMatch.status).where(
            OpenItemMatch.org_id == org_id, OpenItemMatch.status.in_(("confirmed", "proposed"))
        )
    )).all():
        if out.get(row_id) != "confirmed":
            out[row_id] = durum
    return out


@dataclass
class BankaSonucu:
    ozet: Sayfa
    hareketler: Sayfa
    eksikler: list[Eksik]
    satir_sayisi: int


def _hareket_sayfasi(ay: str) -> Sayfa:
    ilk, son = month_bounds(ay)
    return Sayfa(
        ad=SAYFA_HAREKET, baslik="Banka hareketleri",
        dayanak="Defterdeki nakit (banka) hareketleri; tutarlar her satırın kendi para birimindedir, para birimleri toplanmaz.",
        tarih_araligi=f"{bicim.gun(ilk)} - {bicim.gun(son)}",
        kolonlar=[Kolon("Hesap", METIN, 34), Kolon("Para birimi", METIN, 10), Kolon("Tarih", TARIH, 12),
                  Kolon("Açıklama", METIN, 44), Kolon("Karşı taraf", METIN, 28), Kolon("Giriş", PARA, 16),
                  Kolon("Çıkış", PARA, 16), Kolon("Faturayla eşleşme", METIN, 24), Kolon("Not", METIN, 30)],
        bos_mesaj="Bu ay için defterde banka hareketi yok. Bu, ayın hareketsiz olduğunu değil, hareketin kayıtlı olmadığını gösterebilir; "
                  "Eksikler sayfasına bakın.",
    )


def _ozet_sayfasi(ay: str) -> Sayfa:
    ilk, son = month_bounds(ay)
    return Sayfa(
        ad=SAYFA_OZET, baslik="Banka özeti (hesap ve para birimi başına)",
        dayanak="Bakiyeler yalnızca bakiyesi doğrulanmış ekstrelerden okunur; ekstre günü kapsamıyorsa 'bilinmiyor' yazılır. "
                "Para birimleri toplanmaz.",
        tarih_araligi=f"{bicim.gun(ilk)} - {bicim.gun(son)}",
        kolonlar=[Kolon("Hesap", METIN, 34), Kolon("Para birimi", METIN, 10), Kolon("Hareket sayısı", SAYI, 14),
                  Kolon("Ay başı bakiye", PARA, 18), Kolon("Giriş toplamı", PARA, 18), Kolon("Çıkış toplamı", PARA, 18),
                  Kolon("Ay sonu bakiye", PARA, 18), Kolon("Kontrol", METIN, 46)],
        bos_mesaj="Bu ay için banka hesabı ya da hareketi bulunamadı.",
    )


def _kontrol(acilis: int | None, kapanis: int | None, giris: int, cikis: int) -> tuple[str, int | None]:
    if acilis is None or kapanis is None:
        return "Bakiyelerden biri bilinmediği için kontrol yapılamadı.", None
    fark = kapanis - (acilis + giris - cikis)
    if fark == 0:
        return "Tutuyor: ay başı bakiye + girişler - çıkışlar = ay sonu bakiye.", 0
    return f"Tutmuyor: fark {bicim.tutar(fark)}. Ekstrede olup defterde olmayan ya da tekrar eden hareket olabilir.", fark


_YOK = "Eşleşme yok"


def _eslesme_durumu(r: CanonicalTransaction, eslesme: str | None, aktarim: bool) -> tuple[str, str]:
    """(match text, note) of a bank row: a confirmed own transfer, a confirmed or proposed invoice match, or none."""
    if aktarim:
        return "Hesaplar arası aktarım", "Onaylı aktarım: iki hesabın hareketi"
    not_ = "Tarih belgede yazmıyor; tahmin edildi" if r.date_is_estimated else ""
    if eslesme == "confirmed":
        return "Eşleşti", not_
    return ("Eşleşme önerisi var (onaylanmadı)" if eslesme == "proposed" else _YOK), not_


def _hareket_satiri(r: CanonicalTransaction, etiket: str, kod: str, durum: str, not_: str) -> list[Any]:
    gelir = r.direction == "income"
    return [
        etiket, kod or None, r.transaction_date.date() if r.transaction_date else None, r.description or "",
        r.counterparty or "", r.amount_cents if gelir else "", "" if gelir else r.amount_cents, durum, not_,
    ]


def _hesap_ozeti(s: BankaSonucu, etiket: str, kod: str, rows: list[CanonicalTransaction], hesap: Hesap | None,
                 ilk: date, son: date) -> None:
    # One group is one currency; the helper keeps it that way even if a row slipped in with another.
    giris = totals_by_currency([r for r in rows if r.direction == "income"], lambda r: r.amount_cents).get(kod, 0)
    cikis = totals_by_currency([r for r in rows if r.direction != "income"], lambda r: r.amount_cents).get(kod, 0)
    acilis = kapanis = None
    if hesap is not None:
        acilis = kapanis_bakiyesi(hesap, ilk - timedelta(days=1))
        kapanis = kapanis_bakiyesi(hesap, son)
    kontrol, fark = _kontrol(acilis, kapanis, giris, cikis)
    s.ozet.satirlar.append([etiket, kod or None, len(rows), acilis, giris, cikis, kapanis, kontrol])
    _bakiye_eksikleri(s, etiket, kod, hesap, acilis, kapanis, fark)


async def banka_sayfalari(db: AsyncSession, org_id: str, ay: str) -> BankaSonucu:
    """The two bank sheets of the month and what is missing about them."""
    bas, bit = _gunluk_sinir(ay)
    ilk, son = month_bounds(ay)
    satirlar = (await db.execute(
        select(CanonicalTransaction).where(
            CanonicalTransaction.org_id == org_id, CanonicalTransaction.basis == "cash", money_rows(),
            CanonicalTransaction.ledger_status != "excluded",
            CanonicalTransaction.transaction_date >= bas, CanonicalTransaction.transaction_date < bit,
        ).order_by(CanonicalTransaction.transaction_date, CanonicalTransaction.id).limit(MAX_BANKA_SATIRI + 1)
    )).scalars().all()
    if len(satirlar) > MAX_BANKA_SATIRI:
        raise PaketHatasi(
            f"Bu ay {MAX_BANKA_SATIRI:,} banka hareketinden fazlasını içeriyor; paket bu büyüklükte hazırlanamaz. "
            "Ayı bölmek için müşavirinizle günlük ya da haftalık döküm isteyin.".replace(",", "."), status=413)
    hesaplar = await _hesaplar(db, org_id)
    bacaklar = await confirmed_leg_ids(db, org_id)
    eslesme = await _eslesmeler(db, org_id)

    sonuc = BankaSonucu(_ozet_sayfasi(ay), _hareket_sayfasi(ay), [], 0)
    cift_sayilan = [r for r in satirlar if r.ledger_status == "possible_duplicate"]
    gecerli = [r for r in satirlar if r.ledger_status != "possible_duplicate"]
    sonuc.satir_sayisi = len(gecerli)

    grup: dict[tuple[str, str], list[CanonicalTransaction]] = defaultdict(list)
    belirsiz_hesapsiz: dict[str, int] = defaultdict(int)
    hesap_of: dict[tuple[str, str], Hesap | None] = {}
    for r in gecerli:
        hesap = hesaplar.get(r.source_job_id or "")
        etiket = hesap.etiket if hesap else HESAP_BELIRSIZ
        kod = normalise(r.currency)
        grup[(etiket, kod)].append(r)
        hesap_of[(etiket, kod)] = hesap
        if hesap is None:
            belirsiz_hesapsiz[kod] += 1

    eslesmeyen: list[CanonicalTransaction] = []
    for (etiket, kod), rows in sorted(grup.items()):
        for r in rows:
            durum, not_ = _eslesme_durumu(r, eslesme.get(r.id), r.id in bacaklar)
            if durum == _YOK:
                eslesmeyen.append(r)
            sonuc.hareketler.satirlar.append(_hareket_satiri(r, etiket, kod, durum, not_))
        _hesap_ozeti(sonuc, etiket, kod, rows, hesap_of[(etiket, kod)], ilk, son)

    await _hareketsiz_hesaplar(sonuc, hesaplar, set(grup), ay, ilk, son)
    _satir_eksikleri(sonuc, ay, cift_sayilan, belirsiz_hesapsiz, eslesmeyen, bool(hesaplar))
    return sonuc


def _bakiye_eksikleri(s: BankaSonucu, etiket: str, kod: str, hesap: Hesap | None, acilis: int | None,
                      kapanis: int | None, fark: int | None) -> None:
    kod_ = kod or None
    if hesap is None:
        return
    if hesap.belirsiz:
        s.eksikler.append(Eksik(
            "banka", f"{etiket}: hesabın kimliği belirsiz",
            "Bu ekstrenin başka bir ekstreyle aynı hesaba ait olup olmadığı bilinmiyor; bakiyeler birleştirilmedi.",
            para_birimi=kod_, sayfa=SAYFA_OZET, soru="Bu ekstreler aynı banka hesabına mı ait?"))
    if acilis is None:
        s.eksikler.append(Eksik(
            "banka", f"{etiket}: ay başı bakiyesi bilinmiyor",
            "Ayın ilk gününden önceki gün için bakiyesi doğrulanmış bir ekstre yok.", para_birimi=kod_,
            sayfa=SAYFA_OZET, soru="Bu hesabın ay başı bakiyesi nedir? (Hesap özetini ya da önceki ayın ekstresini gönderebilir misiniz?)"))
    if kapanis is None:
        s.eksikler.append(Eksik(
            "banka", f"{etiket}: ay sonu bakiyesi bilinmiyor",
            "Bakiyesi doğrulanmış ekstre ayın son gününe kadar uzanmıyor.", para_birimi=kod_,
            sayfa=SAYFA_OZET, soru="Ayın son günü itibarıyla hesap bakiyesi nedir? (Ay sonu ekstresi gerekli.)"))
    if fark:
        s.eksikler.append(Eksik(
            "banka", f"{etiket}: bakiyeler hareketlerle tutmuyor",
            f"Ay başı bakiye ile ay sonu bakiye arasındaki fark, kayıtlı hareketlerden {bicim.tutar(fark)} farklı.",
            para_birimi=kod_, sayfa=SAYFA_OZET, soru="Ekstrede olup defterde olmayan ya da iki kez yazılmış bir hareket var mı?"))


async def _hareketsiz_hesaplar(s: BankaSonucu, hesaplar: dict[str, Hesap], kullanilan: set[tuple[str, str]],
                               ay: str, ilk: date, son: date) -> None:
    """Accounts that have statements but none for this month: listed as missing, never as a zero month."""
    gorulen: set[str] = {etiket for etiket, _ in kullanilan}
    for hesap in sorted({id(h): h for h in hesaplar.values()}.values(), key=lambda h: h.etiket):
        if hesap.etiket in gorulen:
            continue
        kapsiyor = any(str(e["start"]) <= son.isoformat() and str(e["end"]) >= ilk.isoformat() for e in hesap.kapsam)
        if kapsiyor:
            kapanis = kapanis_bakiyesi(hesap, son)
            acilis = kapanis_bakiyesi(hesap, ilk - timedelta(days=1))
            s.ozet.satirlar.append([hesap.etiket, None, 0, acilis, "", "", kapanis,
                                    "Ekstre ayı kapsıyor ve ay içinde hareket görünmüyor."])
        else:
            s.eksikler.append(Eksik(
                "banka", f"{hesap.etiket}: bu ay için ekstre yok",
                f"Bu hesabın {bicim.ay_adi(ay)} ayını kapsayan bir ekstresi yüklenmemiş; ay hareketsiz diye sayılmadı.",
                sayfa=SAYFA_OZET, soru="Bu hesabın ay ekstresini gönderebilir misiniz?"))


def _eslesmeyen_ozeti(rows: list[CanonicalTransaction]) -> dict[str, dict[str, list[int]]]:
    """currency -> {in/out -> [count, amount]} of the bank rows no invoice accounts for; one currency at a time."""
    out: dict[str, dict[str, list[int]]] = {}
    for yon, secili in (("giris", [r for r in rows if r.direction == "income"]), ("cikis", [r for r in rows if r.direction != "income"])):
        tutarlar = totals_by_currency(secili, lambda r: r.amount_cents)
        for kod, tutar in tutarlar.items():
            adet = sum(1 for r in secili if normalise(r.currency) == kod)
            out.setdefault(kod, {"giris": [0, 0], "cikis": [0, 0]})[yon] = [adet, tutar]
    return out


def _satir_eksikleri(s: BankaSonucu, ay: str, cift: list[CanonicalTransaction], hesapsiz: dict[str, int],
                     eslesmeyen_satirlar: list[CanonicalTransaction], hesap_var: bool) -> None:
    eslesmeyen = _eslesmeyen_ozeti(eslesmeyen_satirlar)
    if not s.satir_sayisi and not hesap_var:
        s.eksikler.append(Eksik(
            "banka", f"{bicim.ay_adi(ay)} için banka verisi yok",
            "Bu ay için ne bir banka ekstresi ne de banka hareketi kayıtlı.", sayfa=SAYFA_HAREKET,
            soru="Bu ayın banka ekstrelerini yükleyebilir misiniz?"))
    if cift:
        s.eksikler.append(Eksik(
            "banka", "Olası tekrar: karar bekleyen banka hareketi",
            "Bu hareketler başka bir kayıtla aynı olabilir; bir kişi karar verene kadar pakete ve toplamlara alınmadı.",
            sayi=len(cift), sayfa=SAYFA_HAREKET, soru="Bu hareketler gerçekten iki ayrı işlem mi, yoksa tekrar mı?"))
    for kod, adet in sorted(hesapsiz.items()):
        s.eksikler.append(Eksik(
            "banka", "Hangi hesaba ait olduğu belirlenemeyen hareket",
            "Bu hareketlerin ekstresi doğrulanmadığı ya da hesaba bağlanamadığı için ay başı/sonu bakiyesi çıkarılamadı.",
            sayi=adet, para_birimi=kod or None, sayfa=SAYFA_HAREKET, soru="Bu hareketler hangi banka hesabına ait?"))
    for kod, yonler in sorted(eslesmeyen.items()):
        giris, cikis = yonler["giris"], yonler["cikis"]
        if not (giris[0] or cikis[0]):
            continue
        parca = []
        if giris[0]:
            parca.append(f"{giris[0]} giriş ({bicim.kur_tutar(giris[1], kod or None)})")
        if cikis[0]:
            parca.append(f"{cikis[0]} çıkış ({bicim.kur_tutar(cikis[1], kod or None)})")
        s.eksikler.append(Eksik(
            "belge", "Faturayla eşleşmeyen banka hareketi",
            "Şu hareketler için eşleşen bir fatura ya da belge kayıtlı değil: " + ", ".join(parca) + ". "
            "Faturası kesilmemiş, başka bir belgeyle kapanmış ya da henüz yüklenmemiş olabilir.",
            sayi=giris[0] + cikis[0], para_birimi=kod or None, sayfa=SAYFA_HAREKET,
            soru="'Eşleşme yok' yazan hareketlerin belgeleri (fatura, makbuz, dekont) hangileri?"))


__all__ = ["BILINMIYOR", "BankaSonucu", "banka_sayfalari", "kapanis_bakiyesi"]
