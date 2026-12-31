"""Rows of a read document that may be a carried balance or a total: asked, never booked in silence.

The readers skip or hold such a line when the running balance shows what it is (`acilis_satiri`, `ozet_zincir`, the balance chain).
Without a balance column ("Tarih; Açıklama; Giriş; Çıkış") nothing did: "Devir Bakiyesi 100.000,00" was booked as income and
"Aylık Gelen Özeti" doubled the income. This step runs over the rows of ONE document, whatever reader produced them:

  1 carried balance   the name says so (`satir_adi.devir_adi`)                                   -> "opening balance or a movement?"
  2 total, by name    the WHOLE name is a total's label (`toplam_adi` TAM)                       -> "may be a total row"
  3 total, name + sum a total's word in the name (or no name) AND the amount equals the sum of
                      every other row of its direction, or the net of all other rows, from at least
                      MIN_NAMED rows; with a head word ("toplam") also the run of rows next to it -> "may be a total row"
  4 total, sum alone  any name; the same equality from at least MIN_ALONE rows. So never in a file of three rows or fewer, where
                      one payment equal to the others is ordinary                                -> "may be a total row"

A row whose own balance step reconciles moved that money: it is never asked here. Nor is a row with an account code or a document
number. Sums are per currency; an unknown currency is a group of its own. Nothing is skipped, corrected or given a direction: the
row waits (`hold.row_reasons`) and is in no total until a person answers.
"""
from __future__ import annotations

from itertools import pairwise
from typing import Any

from app.parsers.satir_adi import KISMI, TAM, devir_adi, toplam_adi, toplam_sozu_var

MIN_NAMED = 2     # rows a named total must add up: "equal to ONE other row" is just two equal amounts
MIN_ALONE = 3     # rows an unnamed one must add up

_SORU = "Bu satır toplam satırı gibi görünüyor"
# Why a row looks like a total: (code, how many rows it adds up). The code goes to the screen; the words stay in the row's raw text.
AD, YANINDAKI, AYNI_YON, NET = "name", "adjacent", "same_direction", "net"
_NEDEN = {
    AD: "adı bir toplam/özet satırının adı", YANINDAKI: "tutarı yanındaki {n} satırın toplamına eşit",
    AYNI_YON: "tutarı aynı yöndeki diğer {n} satırın toplamına eşit", NET: "tutarı diğer {n} satırın net toplamına eşit",
}
Neden = tuple[str, int]


def _yon(row: dict[str, Any]) -> str | None:
    """The booked direction, else what the file's columns said (a file waiting for its one direction question)."""
    return row.get("type") or (row.get("direction_file") or {}).get("read")


def _isaretli(row: dict[str, Any]) -> int | None:
    amount, yon = row.get("amount_cents"), _yon(row)
    if not amount or yon not in ("income", "expense"):
        return None
    return int(amount) if yon == "income" else -int(amount)


def _bakiyesi_tutan(rows: list[dict[str, Any]]) -> set[int]:
    """Rows inside a balance step that reconciles, read in the file order that reconciles more steps (a tie: in both)."""
    at = [i for i, r in enumerate(rows) if r.get("balance_cents") is not None]
    ileri: set[int] = set()
    geri: set[int] = set()
    adim = [0, 0]
    for p, q in pairwise(at):
        fark = int(rows[q]["balance_cents"]) - int(rows[p]["balance_cents"])
        for k, (parca, beklenen, hedef) in enumerate(((range(p + 1, q + 1), fark, ileri), (range(p, q), -fark, geri))):
            tutarlar = [_isaretli(rows[i]) for i in parca]
            if None not in tutarlar and sum(t for t in tutarlar if t is not None) == beklenen:
                adim[k] += 1
                hedef.update(parca)
    return ileri if adim[0] > adim[1] else geri if adim[1] > adim[0] else ileri & geri


def _yanindaki_toplam(i: int, sira: list[int], tutar: dict[int, int]) -> int:
    """How many rows directly above (or below) row `i`, of its direction, add up to its amount; 0 when none do."""
    k = sira.index(i)
    for yan in (reversed(sira[:k]), iter(sira[k + 1:])):
        toplam = 0
        for n, j in enumerate(yan, start=1):
            toplam += tutar[j]
            if toplam == tutar[i] and n >= MIN_NAMED:
                return n
            if toplam >= tutar[i]:
                break
    return 0


def _grup_toplamlari(rows: list[dict[str, Any]], grup: list[int]) -> dict[int, Neden]:
    """{row: why} for the rows of one currency that carry the sum of others."""
    out: dict[int, Neden] = {}
    adlar = {i: toplam_adi(rows[i].get("description")) for i in grup}
    adaylar = [i for i in grup if _aday(rows[i])]
    for i in adaylar:
        if adlar[i] == TAM:
            out[i] = (AD, 0)
    kalan = [i for i in grup if i not in out]
    for i in adaylar:           # subtotals leave first, so that a grand total is compared with the movements alone
        if i in out or not toplam_sozu_var(rows[i].get("description")):
            continue
        sira = [j for j in kalan if (j not in out) and _yon(rows[j]) == _yon(rows[i])]
        if n := _yanindaki_toplam(i, sira, {j: int(rows[j]["amount_cents"]) for j in sira}):
            out[i] = (YANINDAKI, n)
    for adli in (True, False):  # named ones first: an unnamed row is then compared without them
        sira = [i for i in kalan if i not in out]
        isaretli = {i: _isaretli(rows[i]) for i in sira}
        net = sum(t for t in isaretli.values() if t is not None)
        yonlu: dict[str | None, list[int]] = {}
        for i in sira:
            yonlu.setdefault(_yon(rows[i]), []).append(i)
        toplam = {y: sum(int(rows[i]["amount_cents"]) for i in uyeler) for y, uyeler in yonlu.items()}
        en_az = MIN_NAMED if adli else MIN_ALONE
        for i in adaylar:
            if i in out or (adli and adlar[i] != KISMI):
                continue
            tutar, yon, isaret = int(rows[i]["amount_cents"]), _yon(rows[i]), isaretli[i]
            if len(yonlu[yon]) - 1 >= en_az and toplam[yon] - tutar == tutar:
                out[i] = (AYNI_YON, len(yonlu[yon]) - 1)
            elif isaret is not None and None not in isaretli.values() and len(sira) - 1 >= en_az and net - isaret == isaret:
                out[i] = (NET, len(sira) - 1)
    return out


def _aday(row: dict[str, Any]) -> bool:
    return bool(row.get("amount_cents")) and not row.get("account_code") and not row.get("document_id") and not row.get("_tutan")


def supheli_satirlar(rows: list[dict[str, Any]]) -> tuple[set[int], dict[int, Neden]]:
    """({rows that may be a carried balance}, {rows that may be a total: why}) of one document's rows."""
    tutan = _bakiyesi_tutan(rows)
    rows = [{**r, "_tutan": i in tutan} for i, r in enumerate(rows)]
    devir = {i for i, r in enumerate(rows) if _aday(r) and devir_adi(r.get("description"))}
    gruplar: dict[str, list[int]] = {}
    for i, r in enumerate(rows):
        if r.get("amount_cents") and i not in devir and not r.get("opening_question"):
            gruplar.setdefault(str(r.get("currency") or ""), []).append(i)
    toplam: dict[int, Neden] = {}
    for grup in gruplar.values():
        toplam |= _grup_toplamlari(rows, grup)
    return devir, toplam


def supheli_satirlari_sor(sonuc: Any) -> Any:
    """Mark the rows of one read document that must be asked (in place); returns the same `SkillResult`."""
    rows = (sonuc.patch or {}).get("transactions") or []
    devir, toplam = supheli_satirlar(rows)
    for i in devir:     # a reader may have held it as "a total or carried line"; the name says which: one question, the right one
        rows[i].pop("summary_suspect", None)
        rows[i]["opening_question"] = True
    for i, (kod, adet) in toplam.items():
        rows[i]["summary_suspect"] = True
        rows[i]["summary_evidence"] = {"code": kod, "count": adet}
        neden = _NEDEN[kod].format(n=adet)
        rows[i]["raw_text"] = f"{rows[i].get('raw_text') or ''}\n[toplam] {_SORU}: {neden}"
    return sonuc
