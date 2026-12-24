"""The balances a statement STATES about itself, and the check they allow: opening + movements = closing.

A bank's export often says its opening and closing balance above or below the table ("Açılış Bakiyesi: 1.000,00"). They
are read only where a line names them with a label of its own (a prefix of a transaction text is not a label), parsed
with the file's own decimal sign (`dosya_sinyalleri`), and compared with the movements the pipeline read. The check is
shown to the person with the difference; nothing is corrected, and a statement whose rows cannot all be summed (an
unknown direction, an unreadable amount, several currencies with no stated currency) is "hesaplanamadı" with the reason,
never "tutuyor". Nor is there a verdict while a row waits for an answer: whether a carried balance or a total line is a
movement is what is being asked, so "tutuyor" and "tutmuyor" are said only of rows that are all settled.

(A running-balance COLUMN is checked elsewhere, row by row, by the pipeline: `balance_check` in the ingest counts.)
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.parsers.direction import AMOUNT_VALUE_COLUMNS, norm_header
from app.services.ingest.dosya_sinyalleri import metindeki_para, ondalik_ayraci, tutar_coz
from app.services.ingest.table import Tablo, anahtar, bos

ACILIS = "acilis"
KAPANIS = "kapanis"
YANIT_BEKLIYOR = "yanit_bekleyen_satir_var"   # a row waits for a person: no verdict until it is answered
_ETIKETLER = {
    ACILIS: frozenset({"acilis bakiyesi", "acilis bakiye", "devreden bakiye", "devir bakiye", "onceki bakiye", "donem basi bakiye",
                       "opening balance", "beginning balance", "previous balance", "balance brought forward"}),
    KAPANIS: frozenset({"kapanis bakiyesi", "kapanis bakiye", "donem sonu bakiye", "donem sonu bakiyesi", "son bakiye",
                        "closing balance", "ending balance", "balance carried forward"}),
}
_EN_UZUN_SATIR = 300
MAX_SATIR = 25
_BAKIYE_SUTUNLARI = frozenset({"bakiye", "balance", "kalan bakiye", "hesap bakiyesi"})


@dataclass(frozen=True)
class Beyan:
    tur: str                  # ACILIS | KAPANIS
    kurus: int | None         # signed; None: the line names a balance and its amount cannot be read with certainty
    para: str | None          # a currency written next to the amount, if any
    metin: str                # the line as the file wrote it


def _etiket_ve_tutar(metin: str) -> tuple[str, str, str] | None:
    """(label, amount, rest) of "Açılış Bakiyesi: -1.000,00 TL": one left-to-right pass, no backtracking (the text is
    uploaded and may be hostile). The label holds no digit, ':' or '='; the amount starts at the first digit (with its sign
    or opening parenthesis) and runs over digits, '.', ',' and spaces, then an optional ')' and trailing '-'."""
    if len(metin) > _EN_UZUN_SATIR:         # a balance line is short; a long one is not read (and cannot be made to cost time)
        return None
    ilk = next((i for i, c in enumerate(metin) if c.isdigit()), -1)
    if ilk < 0:
        return None
    bas = ilk
    while bas > 0 and metin[bas - 1].isspace():
        bas -= 1
    bas = bas - 1 if bas > 0 and metin[bas - 1] in "-+(" else ilk
    etiket = metin[:bas].rstrip()
    if etiket[-1:] in (":", "="):
        etiket = etiket[:-1].rstrip()
    if ":" in etiket or "=" in etiket or any(c.isdigit() for c in etiket):
        return None
    son = ilk
    while son < len(metin) and (metin[son].isdigit() or metin[son] in ".,\t\n\r\f\v "):
        son += 1
    if son < len(metin) and metin[son] == ")":
        son += 1
    if son < len(metin) and metin[son] == "-":
        son += 1
    return etiket, metin[bas:son].strip(), metin[son:].lstrip()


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
    parca = _etiket_ve_tutar(metin.strip())
    if parca is None or (tur := _tur(parca[0])) is None:
        return None
    return _tutarli(tur, metin, parca[1], ondalik, parca[2])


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
    return str(Decimal(kurus).scaleb(-2))     # kuruş → two decimals, exactly; no division, no rounding


def _hesaplanamadi(base: dict[str, Any], neden: str, **ek: Any) -> dict[str, Any]:
    return {**base, "durum": "hesaplanamadi", "neden": neden, **ek}


def _para_secimi(acilis: Beyan, kapanis: Beyan, rows: list[dict[str, Any]]) -> tuple[str | None, str | None]:
    """(currency of the check, reason it cannot be told): the statement's own currency, else the only one the rows carry."""
    para = acilis.para or kapanis.para
    paralar = {str(r.get("currency") or "").strip() for r in rows}
    if para is None and len(paralar - {""}) == 1 and "" not in paralar:
        para = next(iter(paralar))
    if len(paralar) > 1 and para is None:
        return None, "birden_cok_para_birimi_bakiye_hangisinde_belli_degil"
    return para, None


def kontrol(
    stated: list[Beyan], rows: list[dict[str, Any]], satir_no: Callable[[dict[str, Any]], int | None] = lambda _r: None,
) -> dict[str, Any] | None:
    """The reconciliation of the stated balances with the rows read; None when the file states none.

    One rule for rows that cannot be summed: if ANY row of the check's currency has an unreadable amount or an unknown
    direction, the result is "hesaplanamadı" (never a difference that silently leaves it out), with how many and WHICH
    lines (`satirlar`, from `satir_no`; "kalan_satir" counts those whose line is not known). The same holds for a row that
    waits for a person for any other reason (`hold_reasons`): summed or left out, it would answer the question for them (a
    total line counted as a movement made a statement that holds look wrong). A reason the answers cannot remove (no
    opening balance, two currencies) is said first."""
    acilis = [b for b in stated if b.tur == ACILIS]
    kapanis = [b for b in stated if b.tur == KAPANIS]
    if not acilis and not kapanis:
        return None
    base: dict[str, Any] = {"kaynak": "dosya_beyani", "beyanlar": [{"tur": b.tur, "metin": b.metin} for b in stated]}
    if len(acilis) != 1 or len(kapanis) != 1:
        return _hesaplanamadi(base, "acilis_ya_da_kapanis_bakiyesi_eksik_ya_da_birden_fazla")
    acilis_kurus, kapanis_kurus = acilis[0].kurus, kapanis[0].kurus
    if acilis_kurus is None or kapanis_kurus is None:      # an amount that cannot be read is missing, never zero
        return _hesaplanamadi(base, "bakiye_tutari_okunamadi")
    if (acilis[0].para and kapanis[0].para) and acilis[0].para != kapanis[0].para:
        return _hesaplanamadi(base, "acilis_ve_kapanis_para_birimi_farkli")
    para, neden = _para_secimi(acilis[0], kapanis[0], rows)
    if neden is not None:
        return _hesaplanamadi(base, neden)
    secili = [r for r in rows if para is None or str(r.get("currency") or "").strip() in ("", para)]
    sorunlu = [r for r in secili if r.get("amount_cents") is None or r.get("type") not in ("income", "expense")]
    bekleyen = [r for r in secili if r.get("hold_reasons")]
    if sorunlu or bekleyen:
        neden, sayac, ilgili = (
            ("yonu_ya_da_tutari_belirsiz_satir_var", "belirsiz_satir", sorunlu) if sorunlu else (YANIT_BEKLIYOR, "bekleyen_satir", bekleyen))
        yerler = [n for r in ilgili if (n := satir_no(r)) is not None]
        return _hesaplanamadi(
            base, neden, satirlar=sorted(set(yerler))[:MAX_SATIR], kalan_satir=len(ilgili) - len(yerler), **{sayac: len(ilgili)})
    hareket = sum((r["amount_cents"] if r["type"] == "income" else -r["amount_cents"]) for r in secili)
    fark = kapanis_kurus - (acilis_kurus + hareket)
    return {
        **base, "para": para, "acilis": _dec(acilis_kurus), "hareket_toplami": _dec(hareket), "kapanis": _dec(kapanis_kurus),
        "fark": _dec(fark), "beklenen_kapanis": _dec(acilis_kurus + hareket), "durum": "tutuyor" if fark == 0 else "tutmuyor",
    }
