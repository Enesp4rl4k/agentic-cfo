"""A text-read PDF that shows it holds MORE THAN ONE account, but does not say which currency each row is in.

A plain statement that names no currency is read in the company's confirmed currency and marked assumed (`hold.resolve_currency`).
That stays so for a file with one account. A file that stacks a TL account and a USD account, with no title that names the
currency, must not get the same assumption: its dollar rows would be booked as lira. Here the file's own text is searched for
evidence of a second account; when there is some, every row that has no currency of its own is held (`sheet_conflict` +
`currency_unreadable`, the reasons a workbook of several accounts already uses) with one note for the file. Nothing is guessed:
no row is attributed to a currency, no sign is touched, no row is dropped.

Evidence used (each is a fact of the file, not an inference about money):
  1. a carry-over line ("Devir Bakiye") in the MIDDLE of the file whose balance is neither the balance of the row before it nor of
     the row after it: a new opening balance that does not continue the old chain (a page carry-over equals one of them);
  2. a title line that names a currency ("Dolar Hesabı", "Para Birimi: USD") between rows, a currency no earlier line of the file
     named, with rows above it and rows below it, in a file whose rows were not split by their titles;
  3. the rows WERE split into two or more accounts by their titles, but a title names no currency: those rows' currency is open.

Rejected as unreliable: a currency word on any other non-row line (rate tables and footers say "USD", "TL" on single-account files);
more than one IBAN anywhere (counterparty IBANs sit on description lines); a balance chain that verifies in two parts but not as one
(a missing page or a mistyped balance looks the same, and has nothing to do with currency).
"""
from __future__ import annotations

from typing import Any

from app.parsers.acilis_satiri import names_carry_over
from app.parsers.lines import read_lines
from app.services.ingest.dosya_sinyalleri import metindeki_para
from app.services.ingest.hesap_gruplari import metin_basligi
from app.services.ingest.metin_gruplari import baslik_satiri

KOD = "birden çok hesap"      # `currency_unreadable` of the held rows (shown beside "para birimi okunamadı")
NOT = (
    "Bu dosya birden çok hesap içeriyor gibi görünüyor ve satırların hangi para biriminde olduğu dosyada yazmıyor "
    "({kanit}). Hiçbir satır TL ya da başka bir para birimi sayılmadı; her satırın para birimini siz belirleyin."
)


def devir_noktalari(rows: list[dict[str, Any]]) -> list[int]:
    """The positions of the carry-over lines inside the file whose balance continues neither the row before nor the row after
    it: each one opens another account's block."""
    out: list[int] = []
    bakiyeli = [i for i, r in enumerate(rows) if isinstance(r.get("balance_cents"), int)]
    for k, i in enumerate(bakiyeli):
        if k == 0 or k == len(bakiyeli) - 1 or not names_carry_over(str(rows[i].get("description") or "")):
            continue
        onceki, sonraki = rows[bakiyeli[k - 1]]["balance_cents"], rows[bakiyeli[k + 1]]["balance_cents"]
        if rows[i]["balance_cents"] not in (onceki, sonraki):
            out.append(i)
    return out


def _ikinci_devir(rows: list[dict[str, Any]]) -> bool:
    return bool(devir_noktalari(rows))


def para_basliklari(text: str, satir_no: list[int | None]) -> list[int]:
    """The text lines (numbers) that are a currency-naming title between rows that no earlier non-row line of the file had named."""
    satirlar = read_lines(text)
    # A title that names a money word ("Dolar Hesabı") can be read as an unreadable row: it is a title, not a row.
    satir_kumesi = {n for n in satir_no if n is not None and not baslik_satiri(satirlar[n])}
    onceki: set[str] = set()
    out: list[int] = []
    for n, satir in enumerate(satirlar):
        baslik = metin_basligi(satir) if baslik_satiri(satir) else None
        if isinstance(baslik, tuple) and baslik[0] and baslik[0] not in onceki \
                and any(m < n for m in satir_kumesi) and any(m > n for m in satir_kumesi):
            out.append(n)
        if n not in satir_kumesi:
            onceki |= metindeki_para(satir)
    return out


def _ortada_para_basligi(text: str, satir_no: list[int | None]) -> bool:
    return bool(para_basliklari(text, satir_no))


def kanit(text: str, rows: list[dict[str, Any]], satir_no: list[int | None], bolundu: bool) -> str | None:
    """Which evidence the text shows that it holds more than one account (see the module doc); None when it shows none.
    `rows` and `satir_no` are aligned (the text line each row stands on); `bolundu`: the rows were split by their titles."""
    if _ikinci_devir(rows):
        return "dosyanın ortasında, öncesindeki bakiyenin devamı olmayan ikinci bir devir bakiyesi var"
    if not bolundu and _ortada_para_basligi(text, satir_no):
        return "satırların arasında para birimi söyleyen yeni bir hesap başlığı var"
    if bolundu:
        return "hesaplar başlıklarına göre ayrıldı ama başlık para birimini söylemiyor"
    return None


def bekle(rows: list[dict[str, Any]], neden: str, notlar: list[str], bloklar: list[dict[str, Any]] | None = None) -> int:
    """Hold every row that states no currency of its own; one note for the file. Returns how many rows were held.
    `bloklar` (aligned with `rows`, `metin_blok_kimligi.bloklara_ayir`): the account block each row stands in; it travels with the
    held row so that one currency can be chosen for a whole block (`held_currency_blocks`)."""
    n = 0
    for i, row in enumerate(rows):
        if str(row.get("currency") or "").strip() or row.get("currency_unreadable"):
            continue
        if bloklar is not None:
            row["hesap_blogu"] = bloklar[i]
        row["currency"], row["currency_unreadable"], row["sheet_conflict"] = None, KOD, True
        row["raw_text"] = f"{row.get('raw_text', '')}{chr(10)}[para birimi] dosya birden çok hesap gösteriyor, bu satırın para birimi yazmıyor: belirsiz"
        n += 1
    if n:
        notlar.append(NOT.format(kanit=neden))
    return n
