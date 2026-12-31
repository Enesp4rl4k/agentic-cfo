"""What an upload did, in numbers and words a person can read.

"N kayıt işlendi, M kayıt incelemenizi bekliyor". A text statement is said to be "verified against its balance chain" only when no row of it waits for a person;
otherwise the summary names the verified rows and the waiting ones (`balance_check: verified_partial`).

A row whose date could not be
read is not "processed": it waits among the held rows (reason "tarih okunamadı")
and is in no total. A currency the document did not state, filled from the
company's confirmed currency, is marked `currency_assumed`.
"""
from __future__ import annotations

from typing import Any

# Which way a PDF was read, said to the person: by the positions of its columns, or as plain text (where a column is not known).
PDF_YOLU_METNI = {
    "sutun": "PDF'in sütunları konumlarından tablo olarak okundu",
    "metin": "PDF'te tablo sütunları konumlarından bulunamadı, düz metin olarak okundu",
}


def rows_read(counts: dict[str, Any] | None) -> int:
    """The lines the reader took for ROWS: what "N satır okundu" counts (prova 8, finding 3b).

    `read` is every physical line the reader was handed, and a text (PDF) statement hands over its title, column header,
    address and page footer lines too, so six movements were announced as "12 satır okundu" beside "5 + 1" accounted for.
    A line that is a title, a footer, a blank, a repeated header or the wrapped end of a row above is not a row and is not
    counted; the invariant that every line has a bucket (`okuma.check`) still runs on `read`."""
    c = counts or {}
    return max(0, int(c.get("read", 0)) - sum(
        int(c.get(k, 0)) for k in ("blank", "header_repeats", "non_row_lines", "continuation")
    ))


def ingest_summary(
    accepted: list[dict[str, Any]], registered: dict[str, Any], counts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    held_now = int(registered.get("new", 0)) + int(registered.get("already_waiting", 0))
    assumed = sum(1 for r in accepted if r.get("currency_assumed"))
    assumed_codes = sorted({str(r["currency"]) for r in accepted if r.get("currency_assumed") and r.get("currency")})
    counts = counts or {}
    read = rows_read(counts)
    skipped = int(counts.get("summary_skipped", 0))
    transfers = int(counts.get("account_skipped", 0))
    lost = int(counts.get("unaccounted", 0))
    sheets = int(counts.get("sheet_skipped", 0))
    parts = []
    if read:
        # Every row the reader was handed is in exactly one of these: nothing disappears unseen.
        head = f"{read} satır okundu: {len(accepted)} kaydedildi, {held_now} kararınızı bekliyor, {skipped} özet satırı atlandı"
        if transfers:
            head += f", {transfers} geçiş/kapanış kaydı atlandı"
        if sheets:
            head += f", {sheets} satır başka sayfaların tekrarı olduğu için atlandı"
        parts.append(head)
    else:
        parts.append(f"{len(accepted)} kayıt işlendi")
        if held_now:
            parts.append(f"{held_now} kayıt incelemenizi bekliyor (toplamlara dahil değil)")
    check = counts.get("balance_check")
    outside = int(counts.get("outside_chain", 0))
    if outside:
        # Never plain "doğrulandı": these rows are not links of the balance chain, and nothing has checked them.
        parts.append(f"{outside} satır bakiye zincirinin dışında kaldı ve kararınızı bekliyor; bakiye zinciri bu satırları doğrulamıyor")
    elif check == "verified" and held_now:
        # The chain held for the rows that were booked; rows waiting for a person are not part of that claim, and a
        # statement with a held row is never said to be reconciled as a whole.
        check = "verified_partial"
        parts.append(f"bakiye zinciriyle doğrulanan {len(accepted)} satır; {held_now} satır kararınızı bekliyor")
    elif check == "verified":
        parts.append("bakiye zinciriyle doğrulandı")
    elif check == "unverified":
        # A text (PDF) statement whose running balance could not be chained is never presented as reconciled.
        parts.append("bakiye ile doğrulanamadı")
    if counts.get("pdf_yolu") in PDF_YOLU_METNI:
        parts.append(PDF_YOLU_METNI[counts["pdf_yolu"]])
    parts.extend(str(n) for n in counts.get("notes", []))     # skipped duplicate / hidden sheets, several accounts
    if lost:
        parts.append(f"{lost} satır hesaba katılamadı; dosya gözden geçirilmeli")
    if counts.get("reader_failed"):
        parts.append("bu dosya beklenen biçimde okunamadı, alternatif okuyucu kullanıldı")
    if registered.get("currency_unknown"):
        parts.append(
            f"{registered['currency_unknown']} kaydın para birimi bilinmiyor; şirketin para birimini "
            "onaylarsanız bu kayıtlar serbest bırakılır"
        )
    if registered.get("already_rejected"):
        parts.append(f"{registered['already_rejected']} kayıt daha önce reddedildiği için tekrar sorulmadı")
    if assumed:
        parts.append(f"{assumed} kaydın para birimi belgede yok, şirketin onaylı para birimi kullanıldı")
    return {
        "processed": len(accepted),
        "held": held_now,
        "currency_assumed": assumed,
        # Which currency the rows without one were taken as (the company's confirmed one): the file's result says so.
        "currency_assumed_codes": assumed_codes,
        "already_rejected": int(registered.get("already_rejected", 0)),
        "rows_read": read,
        "summary_lines_skipped": skipped,
        "skipped_lines": list(counts.get("summary_lines", [])),
        "account_lines_skipped": transfers,
        "sheet_rows_skipped": sheets,
        "notes": list(counts.get("notes", [])),
        "unaccounted": lost,
        "reader_fallback": bool(counts.get("reader_failed")),
        "balance_check": check,
        "pdf_yolu": counts.get("pdf_yolu"),
        "outside_chain": outside,
        "summary": "; ".join(parts) + ".",
    } | ({"opening_balances": list(counts["opening_balances"])} if counts.get("opening_balances") else {})
