"""The balances a statement STATES about itself, and the check they allow: opening + movements = closing.

A bank's export often says its opening and closing balance above or below the table ("Açılış Bakiyesi: 1.000,00"). They
are read only where a line names them with a label of its own (a prefix of a transaction text is not a label), parsed
with the file's own decimal sign (`dosya_sinyalleri`), and compared with the movements the pipeline read. The check is
shown to the person with the difference; nothing is corrected, and a statement whose rows cannot all be summed (an
unknown direction, an unreadable amount, several currencies with no stated currency) is "hesaplanamadı" with the reason,
never "tutuyor".

(A running-balance COLUMN is checked elsewhere, row by row, by the pipeline: `balance_check` in the ingest counts.)
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.parsers.direction import AMOUNT_VALUE_COLUMNS, norm_header
from app.services.ingest.dosya_sinyalleri import metindeki_para, ondalik_ayraci, tutar_coz
from app.services.ingest.table import Tablo, anahtar, bos

ACILIS = "acilis"
KAPANIS = "kapanis"
_ETIKETLER = {
    ACILIS: frozenset({"acilis bakiyesi", "acilis bakiye", "devreden bakiye", "devir bakiye", "onceki bakiye", "donem basi bakiye",
                       "opening balance", "beginning balance", "previous balance", "balance brought forward"}),
    KAPANIS: frozenset({"kapanis bakiyesi", "kapanis bakiye", "donem sonu bakiye", "donem sonu bakiyesi", "son bakiye",
                        "closing balance", "ending balance", "balance carried forward"}),
}
_ETIKET_VE_TUTAR = re.compile(r"^(?P<etiket>[^:=\d]*?)\s*[:=]?\s*(?P<tutar>[-+(]?\s*\d[\d.,\s]*\)?-?)\s*(?P<kalan>.*)$")
_BAKIYE_SUTUNLARI = frozenset({"bakiye", "balance", "kalan bakiye", "hesap bakiyesi"})


@dataclass(frozen=True)
class Beyan:
    tur: str                  # ACILIS | KAPANIS
    kurus: int | None         # signed; None: the line names a balance and its amount cannot be read with certainty
    para: str | None          # a currency written next to the amount, if any
    metin: str                # the line as the file wrote it


def _tur(etiket: str) -> str | None:
    adi = norm_header(etiket)
    return next((t for t, kume in _ETIKETLER.items() if adi in kume), None)


def _tutarli(tur: str, metin: str, hucre: Any, ondalik: str | None, yan_metin: str = "") -> Beyan:
    """The balance of a line: `hucre` is read with the file's decimal sign (a number cell stays a number)."""
    t = tutar_coz(hucre, ondalik)
    yan = metindeki_para(yan_metin)
    para = t.para or (next(iter(yan)) if len(yan) == 1 else None)
    if t.kurus is None or t.belirsiz:
        return Beyan(tur, None, para, metin.strip()[:120])
    return Beyan(tur, -t.kurus if t.negatif else t.kurus, para, metin.strip()[:120])


def _beyan(metin: str, ondalik: str | None) -> Beyan | None:
    """A line that is a label and an amount: "Açılış Bakiyesi: 1.000,00 TL"."""
    m = _ETIKET_VE_TUTAR.match(metin.strip())
    if not m or (tur := _tur(m.group("etiket"))) is None:
        return None
    return _tutarli(tur, metin, m.group("tutar").strip(), ondalik, m.group("kalan"))


def _satir_beyani(basliklar: list[str], satir: list[Any], ondalik: str | None) -> Beyan | None:
    """A table row that is a balance line: a label cell and a number, the number taken from the balance column when
    there is one, else from the row's only numeric cell (two numbers and no balance column: not read)."""
    if (tek := next((b for c in satir if isinstance(c, str) and (b := _beyan(c, ondalik)) is not None), None)) is not None:
        return tek          # label and amount in ONE cell: "Kapanış Bakiyesi: 2.000,00"
    hucreler = [(i, c) for i, c in enumerate(satir) if not bos(c)]
    etiket = next(((i, str(c).strip(), t) for i, c in hucreler if isinstance(c, str) and (t := _tur(c)) is not None), None)
    if etiket is None:
        return None
    metin = " ".join(str(c).strip() for _, c in hucreler)
    sutun = next((i for i, h in enumerate(basliklar) if anahtar(h) in _BAKIYE_SUTUNLARI and i < len(satir) and not bos(satir[i])), None)
    if sutun is not None:
        return _tutarli(etiket[2], metin, satir[sutun], ondalik)
    sayisal = [c for i, c in hucreler if i != etiket[0] and tutar_coz(c, ondalik).kurus is not None]
    if len(sayisal) == 1:
        return _tutarli(etiket[2], metin, sayisal[0], ondalik)
    return Beyan(etiket[2], None, None, metin[:120])


def beyanlar(tablo: Tablo) -> list[Beyan]:
    """Opening / closing balances the file states: in the lines above the table and in its label-only rows."""
    tutar_sutunlari = [i for i, h in enumerate(tablo.basliklar) if norm_header(h) in AMOUNT_VALUE_COLUMNS]
    ondalik = ondalik_ayraci([r[i] for r in tablo.satirlar for i in tutar_sutunlari if i < len(r)])
    out = [b for line in tablo.ust_satirlar if (b := _beyan(line, ondalik)) is not None]
    out += [b for r in tablo.satirlar if (b := _satir_beyani(tablo.basliklar, r, ondalik)) is not None]
    return out


def _dec(kurus: int) -> str:
    return str((Decimal(kurus) / 100).quantize(Decimal("0.01")))


def kontrol(stated: list[Beyan], rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The reconciliation of the stated balances with the rows read; None when the file states none."""
    acilis = [b for b in stated if b.tur == ACILIS]
    kapanis = [b for b in stated if b.tur == KAPANIS]
    if not acilis and not kapanis:
        return None
    base: dict[str, Any] = {"kaynak": "dosya_beyani", "beyanlar": [{"tur": b.tur, "metin": b.metin} for b in stated]}
    if len(acilis) != 1 or len(kapanis) != 1:
        return {**base, "durum": "hesaplanamadi", "neden": "acilis_ya_da_kapanis_bakiyesi_eksik_ya_da_birden_fazla"}
    if acilis[0].kurus is None or kapanis[0].kurus is None:
        return {**base, "durum": "hesaplanamadi", "neden": "bakiye_tutari_okunamadi"}
    if (acilis[0].para and kapanis[0].para) and acilis[0].para != kapanis[0].para:
        return {**base, "durum": "hesaplanamadi", "neden": "acilis_ve_kapanis_para_birimi_farkli"}
    para = acilis[0].para or kapanis[0].para
    paralar = {str(r.get("currency") or "").strip() for r in rows}
    if para is None and len(paralar - {""}) == 1 and "" not in paralar:
        para = next(iter(paralar))
    if len(paralar) > 1 and para is None:
        return {**base, "durum": "hesaplanamadi", "neden": "birden_cok_para_birimi_bakiye_hangisinde_belli_degil"}
    secili = [r for r in rows if para is None or str(r.get("currency") or "").strip() in ("", para)]
    sorunlu = [r for r in secili if r.get("amount_cents") is None or r.get("type") not in ("income", "expense")]
    if sorunlu:
        return {**base, "durum": "hesaplanamadi", "neden": "yonu_ya_da_tutari_belirsiz_satir_var", "belirsiz_satir": len(sorunlu)}
    hareket = sum((r["amount_cents"] if r["type"] == "income" else -r["amount_cents"]) for r in secili)
    fark = kapanis[0].kurus - (acilis[0].kurus + hareket)
    return {
        **base, "para": para, "acilis": _dec(acilis[0].kurus), "hareket_toplami": _dec(hareket), "kapanis": _dec(kapanis[0].kurus),
        "fark": _dec(fark), "beklenen_kapanis": _dec(acilis[0].kurus + hareket), "durum": "tutuyor" if fark == 0 else "tutmuyor",
    }
