"""The Monday e-mail: "what your cash is, what you pay this week, what waits for your answer". Content only.

Pure: `build` turns `EmailData` (facts already read, `services/monday_email_queue.gather`) into the message,
`render_text` / `render_html` write it. No database, no clock, nothing is sent.

Rules of the content. The system proposes, the person decides: no advice, no forecast of direction. Cash is stated
per currency and never added across currencies; an unknown figure says "bilinmiyor"; a payment estimated from the
bank history says so. E-mail is not a safe channel, so the data this module takes has no field for a customer or
supplier name, an IBAN, a description or a file name: amounts, dates and fixed words only.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from app.core.currency_totals import fmt_money
from app.core.turkish import long_date

PAYMENTS_SHOWN = 5  # per currency
QUESTIONS_SHOWN = 3
_NO_CURRENCY = "para birimi bilinmiyor"  # a currency of "": the stored value was not a known code


@dataclass(frozen=True)
class Balance:
    currency: str  # a known ISO 4217 code, or "" (see `monday_email_queue._code`)
    cents: int | None  # None: unknown, never zero
    as_of: str | None = None
    stale: bool = False
    assumed: bool = False


@dataclass(frozen=True)
class Payment:
    currency: str
    cents: int
    on: str  # ISO date
    label: str  # fixed words ("Fatura ödemesi", a statutory tax title), never a name
    estimated: bool = False  # inferred from the company's own past payments
    note: str = ""


@dataclass(frozen=True)
class EmailData:
    week_start: str
    week_end: str
    has_data: bool
    balances: tuple[Balance, ...] = ()
    balance_notes: tuple[str, ...] = ()
    payments: tuple[Payment, ...] = ()
    missing_essentials: str = ""  # "kira ve maaş" when no such item is known
    question_count: int = 0
    questions: tuple[str, ...] = ()  # one sentence each
    excluded_from_figures: bool = False  # something waiting is in no figure


@dataclass(frozen=True)
class Block:
    title: str
    lines: tuple[str, ...]
    warning: bool = False


@dataclass(frozen=True)
class MondayEmail:
    subject: str
    heading: str
    blocks: tuple[Block, ...]
    link: str
    preferences_link: str
    brand: str


def _stale_block(balances: tuple[Balance, ...]) -> Block | None:
    dated = [b for b in balances if b.cents is not None and b.as_of]
    old = [b for b in dated if b.stale]
    if not old:
        return None
    day = long_date(max(str(b.as_of) for b in old))
    return Block(f"Dikkat: son ekstre {day}", ("Aşağıdaki rakamlar güncel olmayabilir.",), warning=True)


def _cash_block(data: EmailData) -> Block:
    lines = []
    for b in data.balances:
        name = b.currency or _NO_CURRENCY.capitalize()
        if b.cents is None:
            lines.append(f"{name}: bilinmiyor")
            continue
        notes = [f"{long_date(b.as_of)} ekstresi"] if b.as_of else []
        if b.assumed:
            notes.append("kesin değil")
        lines.append(f"{name}: {fmt_money(b.cents, b.currency)}" + (f" ({', '.join(notes)})" if notes else ""))
    return Block("Kasanız", (*(lines or ["bilinmiyor"]), *data.balance_notes))


def _payment_line(p: Payment) -> str:
    said = ("" if p.currency else _NO_CURRENCY, "tahmini, geçmiş ödemelerinizden" if p.estimated else "", p.note)
    marks = [m for m in said if m]
    tail = f" ({'; '.join(marks)})" if marks else ""
    return f"{long_date(p.on)}: {p.label}, {fmt_money(p.cents, p.currency)}{tail}"


def _total_line(items: list[Payment], currency: str, head: str) -> str:
    total = sum(p.cents for p in items)
    estimated = sum(p.cents for p in items if p.estimated)
    part = f" (bunun {fmt_money(estimated, currency)} kadarı tahmini)" if estimated else ""
    return f"{head}: {fmt_money(total, currency)}{part}"


def _payments_block(data: EmailData) -> Block:
    lines: list[str] = []
    for currency in dict.fromkeys(p.currency for p in data.payments):  # one total per currency, never across
        items = sorted((p for p in data.payments if p.currency == currency), key=lambda p: (p.on, -p.cents))
        shown, rest = items, []
        if len(items) > PAYMENTS_SHOWN:  # the largest are shown, by date; the others as one sum
            largest = sorted(items, key=lambda p: -p.cents)[:PAYMENTS_SHOWN]
            shown = [p for p in items if p in largest]
            rest = [p for p in items if p not in largest]
        lines += [_payment_line(p) for p in shown]
        if not currency:  # these may be in different currencies: counted, never added up
            if rest:
                lines.append(f"Diğer {len(rest)} ödeme ({_NO_CURRENCY}, toplanmadı)")
            continue
        if rest:
            lines.append(_total_line(rest, currency, f"Diğer {len(rest)} ödeme"))
        if len(items) > 1:
            lines.append(_total_line(items, currency, f"{currency} toplamı"))
    if not lines:
        lines.append("Bu hafta için bildiğimiz bir ödeme yok.")
    if data.missing_essentials:
        lines.append(f"Bildiğimiz ödemeler arasında {data.missing_essentials} kalemi yok.")
    return Block("Bu haftaki ödemeler", tuple(lines))


def _questions_block(data: EmailData) -> Block:
    if not data.question_count:
        return Block("Yanıtınızı bekleyen sorular", ("Bekleyen soru yok.",))
    lines = [f"{data.question_count} soru yanıtınızı bekliyor.", *data.questions[:QUESTIONS_SHOWN]]
    if data.excluded_from_figures:
        lines.append("Yanıt bekleyen kayıtlar yukarıdaki rakamlara dahil değil.")
    return Block("Yanıtınızı bekleyen sorular", tuple(lines))


def build(data: EmailData, *, app_url: str, brand: str) -> MondayEmail | None:
    """The message, or None when there is nothing known about the company (no invented calm week)."""
    if not data.has_data:
        return None
    base = app_url.rstrip("/")
    blocks = (_stale_block(data.balances), _cash_block(data), _payments_block(data), _questions_block(data))
    return MondayEmail(
        subject=f"{brand}: haftanız, {long_date(data.week_start)}",  # no amounts: subjects show on lock screens
        heading=f"{long_date(data.week_start)} – {long_date(data.week_end)} haftası",
        blocks=tuple(b for b in blocks if b is not None),
        link=f"{base}/bu-hafta",
        preferences_link=f"{base}/settings/workspace",
        brand=brand,
    )


_WHY = "Bu e-postayı, haftalık e-postayı açtığınız için aldınız."
_LINK_TEXT = "Bu hafta sayfasını aç"
_PREFERENCES_TEXT = "Tercihinizi değiştirmek ya da bu e-postayı kapatmak için"


def render_text(mail: MondayEmail) -> str:
    parts = [mail.heading]
    parts += ["\n".join([b.title, *(f"- {line}" for line in b.lines)]) for b in mail.blocks]
    parts.append(f"{_LINK_TEXT}: {mail.link}")
    parts.append(f"--\n{mail.brand}\n{_WHY}\n{_PREFERENCES_TEXT}: {mail.preferences_link}")
    return "\n\n".join(parts)


def render_html(mail: MondayEmail) -> str:
    """Inline styles only; no image, no remote resource, no tracking: the two links are the app's own, unchanged."""
    cards = []
    for b in mail.blocks:
        box = "background:#fff4e5;border:1px solid #f0b35a;" if b.warning else "background:#ffffff;border:1px solid #e3e3df;"
        lines = "".join(f'<p style="margin:6px 0 0;font-size:15px;line-height:1.5;">{escape(x)}</p>' for x in b.lines)
        cards.append(
            f'<div style="{box}border-radius:8px;padding:14px 16px;margin:0 0 12px;">'
            f'<h2 style="margin:0;font-size:16px;">{escape(b.title)}</h2>{lines}</div>'
        )
    return (
        '<!doctype html><html lang="tr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(mail.subject)}</title></head>"
        '<body style="margin:0;padding:0;background:#f4f4f1;color:#1d1d1b;font-family:Arial,Helvetica,sans-serif;">'
        '<div style="max-width:560px;margin:0 auto;padding:20px 14px;overflow-wrap:anywhere;">'
        f'<p style="margin:0 0 4px;font-size:13px;color:#5f5f59;">{escape(mail.brand)}</p>'
        f'<h1 style="margin:0 0 16px;font-size:20px;line-height:1.3;">{escape(mail.heading)}</h1>'
        f"{''.join(cards)}"
        f'<p style="margin:20px 0;"><a href="{escape(mail.link)}" style="display:inline-block;background:#1d1d1b;'
        f'color:#ffffff;text-decoration:none;padding:12px 20px;border-radius:6px;font-size:15px;">{_LINK_TEXT}</a></p>'
        f'<p style="margin:24px 0 0;font-size:12px;line-height:1.6;color:#5f5f59;">{_WHY}<br>'
        f'<a href="{escape(mail.preferences_link)}" style="color:#5f5f59;">Tercihler ve e-postayı kapatma</a></p>'
        "</div></body></html>"
    )
