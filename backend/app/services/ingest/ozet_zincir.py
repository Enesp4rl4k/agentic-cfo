"""Page totals and carried-forward lines of a statement: not movements, when the balance chain says so.

A bank that prints its statement page by page adds lines like "Sayfa Toplamı", "Nakli Yekûn", "Genel Toplam" or
"Devreden sayfa devri". They sum or carry what is already above them; read as a deposit or a payment they would be
counted twice, and today such a line, with a debit AND a credit, or none, is held with "tutar yok / yön belirsiz".

A line is taken out of the movements only when the file itself proves it moved no money:

  * its description is ENTIRELY one of these phrases ("Toplam fatura ödemesi" and "Genel Giderler Ödemesi" are
    transactions: never a prefix match), and
  * the balance written on it is the balance of the row before it (the balance did not move across the line), or
    the line has no amount and no balance and the next row's balance differs from the one before by exactly that
    row's own amount (the chain runs through the line unbroken).

When that cannot be shown (no balance column, or the balance moves) nothing here applies: the line stays asked.
Pure functions, no I/O; `devir.devir_siniflari` calls this next to the opening-balance rule.
"""
from __future__ import annotations

from app.parsers.acilis_satiri import tr_para
from app.parsers.balance_chain import date_orders
from app.parsers.direction import _SUMMARY_LINES, norm_header

PAGE_PHRASES = frozenset({
    "sayfa toplami", "sayfa toplam", "sayfa ara toplami", "sayfa ara toplam", "sayfa sonu toplami", "sayfa sonu",
    "nakli yekun", "nakil yekun", "yekun", "genel yekun", "toplam yekun", "yekun toplam",
    "nakli sayfa devri", "nakil sayfa devri", "devreden sayfa devri", "devreden sayfa", "sayfa devri", "sayfa devir",
    "onceki sayfadan devir", "onceki sayfa devri", "onceki sayfadan nakil", "sonraki sayfaya devir",
    "sonraki sayfaya nakil", "sonraki sayfaya devreden", "nakli sayfa", "nakil sayfa", "nakli", "nakil",
    "page total", "page subtotal", "carried forward", "carried over", "brought forward from previous page",
    "previous page", "next page",
})

UNCHANGED_REASON = (
    "bakiye bu satırdan önce ve sonra aynı kaldı ({balance}); sayfa/genel toplam ya da nakil satırı olarak okundu, "
    "hareket sayılmadı"
)
NO_AMOUNT_REASON = (
    "tutarı yok ve bakiye zinciri bu satırın üzerinden kesintisiz sürüyor; sayfa/genel toplam ya da nakil satırı "
    "olarak okundu, hareket sayılmadı"
)


def is_page_phrase(description: str) -> bool:
    """The WHOLE description is a page-total / carry phrase (a trailing page number does not matter)."""
    if len(description) > 200:
        return False
    words = norm_header(description).split()
    while words and words[-1].isdigit():
        words.pop()
    phrase = " ".join(words)
    return phrase in PAGE_PHRASES or phrase in _SUMMARY_LINES


def _verified(
    chain: list[int], descs: list[str], amounts: list[int | None], bals: list[int | None], already: frozenset[int],
) -> dict[int, str]:
    out: dict[int, str] = {}
    before: int | None = None
    for pos, i in enumerate(chain):
        balance = bals[i]
        if i not in already and before is not None and is_page_phrase(descs[i]):
            if balance is not None and balance == before:
                out[i] = UNCHANGED_REASON.format(balance=tr_para(balance))
            elif balance is None and not amounts[i]:
                nxt = next((j for j in chain[pos + 1:] if bals[j] is not None), None)
                if nxt is not None and amounts[nxt] and abs(bals[nxt] - before) == amounts[nxt]:  # type: ignore[operator]
                    out[i] = NO_AMOUNT_REASON
        if balance is not None:
            before = balance
    return out


def ozet_satirlari(
    descs: list[str], amounts: list[int | None], bals: list[int | None], dates: list[str | None],
    rows: list[int], already: frozenset[int] = frozenset(),
) -> dict[int, str]:
    """{row: why it is a page total / carry line and no movement} for the rows the balance chain proves it of.

    `rows` are the statement's own rows in file order; `already` are lines known not to be movements (their balance
    starts the chain, they are never classified here). Row order is read from the dates like the opening-balance rule."""
    if not rows:
        return {}
    orders = date_orders([dates[i] for i in rows])
    walks = [rows[::-1]] if orders == (True,) else [rows] if orders == (False,) else [rows, rows[::-1]]
    found: dict[int, str] = {}
    for chain in walks:
        found = {**_verified(chain, descs, amounts, bals, already), **found}
    return found
