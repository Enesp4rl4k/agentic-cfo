"""Tahsilat hatırlatması taslağı: the words of a payment reminder the owner may copy, built from the records alone.

The product sends nothing and asks no model for words. The text below is a fixed template filled with what the
company's own open receivables say: the document number when the record has one, the due date, the days past it
and the amount still owed, one subtotal PER currency (never added across currencies). Three tones, all polite:
no threat, no legal claim, no interest or penalty (the product does not know the contract). A day the customer
promised to pay (the owner's own statement, `receivable_chase`) is said back to them in the text; a promise whose
day has not come yet is not a reason to remind (`Promise.suggested`).

Pure functions, no I/O: `app/services/reminder_customers.py` reads the records and calls these.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.core.currency_totals import MISSING_MARK, fmt_money, normalise, totals_by_currency

TONES = ("nazik", "ikinci", "son")
MAX_LISTED = 10   # lines in the message itself; the rest are counted and the whole list is a separate table

_MONTHS_TR = (
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)

_INTRO = {
    "nazik": (
        "Umarız iyisiniz. Kayıtlarımıza göre aşağıdaki alacaklarımızın vadesi geçmiş görünüyor. "
        "Gözden kaçmış olabileceğini düşündüğümüz için hatırlatmak istedik."
    ),
    "ikinci": (
        "Bu konuda daha önce de sizinle iletişime geçmiştik. "
        "Kayıtlarımıza göre aşağıdaki alacaklarımızın vadesi hâlâ geçmiş görünüyor."
    ),
    "son": (
        "Bu konudaki son hatırlatma mesajımızdır. "
        "Kayıtlarımıza göre aşağıdaki alacaklarımızın vadesi geçmiş görünüyor."
    ),
}

_ASK = {
    "nazik": (
        "Ödemeyi yaptıysanız bu mesajı dikkate almayınız; dekontu paylaşırsanız kayıtlarımızı güncelleriz. "
        "Henüz yapılmadıysa ödemeyi hangi tarihte yapabileceğinizi bize bildirir misiniz?"
    ),
    "ikinci": (
        "Ödeme yapıldıysa dekontu paylaşmanızı rica ederiz. "
        "Henüz yapılmadıysa ödemeyi hangi tarihte yapabileceğinizi bize bildirir misiniz?"
    ),
    "son": (
        "Ödeme yapıldıysa dekontu paylaşmanızı rica ederiz. Henüz yapılmadıysa ödeme için net bir tarih "
        "paylaşmanızı, bir güçlük varsa bunu bize bildirmenizi rica ederiz; birlikte bir çözüm bulmak isteriz."
    ),
}

_SUBJECT = {
    "nazik": "Vadesi geçen ödemeler hakkında",
    "ikinci": "Vadesi geçen ödemeler hakkında ikinci hatırlatma",
    "son": "Vadesi geçen ödemeler hakkında son hatırlatma",
}


def long_date(day: date) -> str:
    """"12 Kasım 2026": the day as a Turkish sentence writes it, never the ISO form."""
    return f"{day.day} {_MONTHS_TR[day.month - 1]} {day.year}"


@dataclass(frozen=True)
class ReminderItem:
    """One overdue receivable as the record holds it. `amount_cents` is what is STILL owed."""

    id: str
    document_no: str | None
    issue_date: date
    due_date: date
    amount_cents: int
    paid_cents: int
    currency: str
    description: str | None
    payment_note: str | None

    def days_overdue(self, today: date) -> int:
        return (today - self.due_date).days


@dataclass(frozen=True)
class Promise:
    """What the owner wrote down about the day this customer said they would pay."""

    state: str                 # none | upcoming | passed | several
    dates: tuple[date, ...]
    suggested: bool            # a reminder is proposed unless a promised day has not passed yet

    @property
    def single(self) -> date | None:
        return self.dates[0] if len(self.dates) == 1 else None


def promise_of(dates: Sequence[date], today: date) -> Promise:
    """No promised day: `none`. One day: `upcoming` (today or later) or `passed`. Several different days: `several`
    (the text names none of them; the screen lists them). A reminder is not suggested while the latest day is
    today or ahead: the customer was given until then."""
    days = tuple(sorted(set(dates)))
    if not days:
        return Promise("none", (), True)
    ahead = days[-1] >= today
    state = "several" if len(days) > 1 else ("upcoming" if ahead else "passed")
    return Promise(state, days, not ahead)


def totals(items: Sequence[ReminderItem]) -> list[dict[str, Any]]:
    """One line per currency: how many items and what is owed. Currencies are never added together."""
    sums = totals_by_currency(items, lambda i: i.amount_cents)
    counts = Counter(normalise(i.currency) for i in items)
    return [{"currency": c, "count": counts[c], "amount_cents": sums[c]} for c in sorted(sums)]


def ordered(items: Sequence[ReminderItem]) -> list[ReminderItem]:
    """Most days overdue first; the same day, the larger amount first; then the id, so the order is stable."""
    return sorted(items, key=lambda i: (i.due_date, -i.amount_cents, i.id))


def _line(item: ReminderItem, today: date) -> str:
    who = f"Fatura no {item.document_no}, " if item.document_no else ""
    return f"- {who}vade {long_date(item.due_date)}, {item.days_overdue(today)} gün gecikmiş, {fmt_money(item.amount_cents, item.currency)}"


def _promise_sentence(promise: Promise) -> str | None:
    day = promise.single
    if day is None:
        return None
    if promise.state == "passed":
        return f"{long_date(day)} tarihinde ödeme yapılacağını belirtmiştiniz; ancak bu tarih geçti ve ödeme henüz kayıtlarımıza yansımamış görünüyor."
    return f"{long_date(day)} tarihinde ödeme yapılacağını belirtmiştiniz; bu tarihi bir kez daha teyit etmek isteriz."


def _total_lines(rows: list[dict[str, Any]]) -> list[str]:
    if len(rows) == 1:
        r = rows[0]
        return [f"Toplam ({r['count']} kalem): {fmt_money(r['amount_cents'], r['currency'])}"]
    return ["Para birimine göre toplamlar (birbirine eklenmemiştir):",
            *[f"- {fmt_money(r['amount_cents'], r['currency'])} ({r['count']} kalem)" for r in rows]]


def full_table(items: Sequence[ReminderItem], today: date) -> str:
    """Every item, tab separated so it pastes into a sheet or a mail as a table. A missing document number is a dash."""
    head = "Fatura no\tVade tarihi\tGecikme (gün)\tTutar"
    rows = [
        f"{i.document_no or MISSING_MARK}\t{long_date(i.due_date)}\t{i.days_overdue(today)}\t{fmt_money(i.amount_cents, i.currency)}"
        for i in ordered(items)
    ]
    return "\n".join([head, *rows])


def build_text(
    *, company: str, customer: str, items: Sequence[ReminderItem], tone: str, promise: Promise, today: date,
) -> dict[str, Any]:
    """The subject and body of the reminder, and how many items the body lists / leaves to the table."""
    if tone not in TONES:
        raise ValueError(f"unknown tone {tone!r}")
    rows = ordered(items)
    listed, hidden = rows[:MAX_LISTED], rows[MAX_LISTED:]
    lines = [f"Sayın {customer} Yetkilisi,", "", _INTRO[tone]]
    sentence = _promise_sentence(promise)
    if sentence:
        lines += ["", sentence]
    lines += ["", "Vadesi geçen kalemler:", *[_line(i, today) for i in listed]]
    if hidden:
        lines.append(f"- ve {len(hidden)} kalem daha")
    lines += ["", *_total_lines(totals(rows))]
    if hidden:
        lines += ["", "Tüm kalemlerin ayrıntılı listesini isterseniz ayrıca iletebiliriz."]
    lines += ["", _ASK[tone], "", "Saygılarımızla,", company]
    return {"subject": f"{_SUBJECT[tone]}: {company}", "body": "\n".join(lines), "listed": len(listed), "hidden": len(hidden)}
