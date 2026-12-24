"""The wording of the Monday briefing: the call order of overdue receivables, what the week's inflow depends on,
and the three canonical sentences (split from `monday_briefing`; nothing here reads the database)."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.core.turkish import fold, lower_first
from app.services.briefing_text import balance_note as _balance_note
from app.services.cash_radar import _fmt
from app.services.essential_obligations import missing_phrase_tr
from app.services.radar_verdict import stale_sentence

# Above this share of estimated or assumed money the sentences say the week rests on estimates.
ESTIMATED_MAJORITY = 0.5


COLLECTION_ORDER_RULE = "Sıra: önce en büyük tutar, eşitse en çok gün geciken."


def _days_late(row: dict[str, Any], anchor: date) -> int:
    due = row.get("due_date")
    return max(0, (anchor - date.fromisoformat(str(due)[:10])).days) if due else 0


def overdue_call_order(overdue: list[dict[str, Any]], anchor: date) -> list[dict[str, Any]]:
    """The overdue receivables in the order to call: the largest amount first, then the most days late.

    One rule, said on the screen (`COLLECTION_ORDER_RULE`). No score, no probability: two numbers the owner can see.
    """
    return sorted(
        overdue,
        key=lambda r: (
            -int(r["amount_cents"]),
            -_days_late(r, anchor),
            str(r.get("counterparty") or ""),
        ),
    )


def expected_receivable_detail(row: dict[str, Any], currency: str | None) -> str:
    """This week's largest receivable, saying what about it is an estimate: only its day (an invoice placed by the
    customer's average delay: its amount is the document's), or the amount itself (a projected inflow)."""
    estimated = row.get("basis") == "estimated"
    day_only = estimated and row.get("basis_reason") == "customer_average_delay"
    return (
        f"{'tahmini ' if estimated and not day_only else ''}{_fmt(row['amount_cents'], currency)} tutarındaki alacağın "
        f"{'tahmini tarihle ' if day_only else ''}bu hafta tahsil edilmesi bekleniyor."
    )


def late_payer_dependency(radar: Any, anchor: date) -> tuple[int, int, list[str]]:
    """(cents, days, names): this week's receivables from customers that have an overdue receivable right now.

    The radar counts such an invoice on its due date because it has no other day; that is a stated assumption,
    not a forecast, and the headline says how much of the week it carries. Days: the longest the customer is late."""
    week_1 = radar.weeks[0] if radar.weeks else None
    if week_1 is None or not radar.overdue_receivables:
        return 0, 0, []
    late: dict[str, int] = {}
    for row in radar.overdue_receivables:
        key = fold(str(row.get("counterparty") or ""))
        if key:
            late[key] = max(late.get(key, 0), _days_late(row, anchor))
    cents, days, names = 0, 0, []
    for row in week_1.receivables:
        key = fold(str(row.get("counterparty") or ""))
        if key in late and late[key] > 0:
            cents += int(row["amount_cents"])
            days = max(days, late[key])
            if row["counterparty"] not in names:
                names.append(str(row["counterparty"]))
    return cents, days, names


def _generate_deterministic_sentences(
    net_change_cents: int,
    end_balance_cents: int,
    starting_cash_cents: int | None,
    approaching_title: str,
    approaching_amount_cents: int,
    approaching_date: str | None,
    action_title: str,
    action_detail: str,
    action_amount_cents: int,
    not_included: list[str] | None = None,
    balance_as_of: str | None = None,
    balance_age_days: int = 0,
    balance_stale: bool = False,
    week_estimated_share: float = 0.0,
    horizon_estimated_share: float = 0.0,
    held_caveat: str = "",
    currency: str | None = None,
    inflow_note: str = "",
    late_payer: tuple[int, int, list[str]] = (0, 0, []),
    gap_context: str = "",
    history_only: bool = False,
    missing_essentials: tuple[str, ...] = (),
    action_week: int = 1,
    approaching_estimated: bool = False,
) -> tuple[str, str, str]:
    """Build the canonical 3-sentence briefing from verified radar facts."""
    balance_known = starting_cash_cents is not None

    # Sentence 1: Radar Net Change. Without a proven starting balance the radar only
    # knows the movement, so no balance is stated.
    late_cents, late_days, late_names = late_payer
    if net_change_cents > 0 and late_cents:
        # No reassuring verb: part of this figure rests on a customer who is late today.
        move = f"{_fmt(net_change_cents, currency)} tutarında net giriş görünüyor"
    elif net_change_cents > 0:
        move = f"{_fmt(net_change_cents, currency)} tutarında net giriş beklenmektedir"
    elif net_change_cents < 0:
        move = f"{_fmt(abs(net_change_cents), currency)} tutarında net çıkış beklenmektedir"
    else:
        move = None
    note = _balance_note(balance_as_of, balance_age_days, balance_stale)
    note = f"; {note}" if note else ""
    if balance_known and balance_stale and balance_as_of:
        # The freshest statement is too old: no week-end balance and no verdict (`radar_verdict`), only what is missing.
        sentence_1 = stale_sentence(balance_as_of, balance_age_days)
        if move:
            sentence_1 += f" Radarda bilinen kalemlerden bu hafta {move}; bu, güncel bir bakiyeye karşı hesaplanmadı."
    elif balance_known and move:
        sentence_1 = (
            f"Bu hafta net nakit pozisyonunuzda {move} "
            f"(tahmini hafta sonu bakiyesi: {_fmt(end_balance_cents, currency)}{note})."
        )
    elif balance_known and history_only and not balance_stale:
        # Nothing was entered for the week and the statement history suggests nothing: that is no "no movement expected".
        sentence_1 = (
            f"Bu hafta için girilmiş bir ödeme ya da alacak yok; radarda yalnız ekstre geçmişinden çıkarılan tahminler var "
            f"(bakiye: {_fmt(end_balance_cents, currency)}{note})."
        )
    elif balance_known and missing_essentials and not balance_stale:
        # Something was entered, but not everything that makes a quiet week believable (rent, payroll, tax).
        sentence_1 = (
            f"Bu hafta girilen kalemlerde net bir nakit hareketi görünmüyor (bakiye: {_fmt(end_balance_cents, currency)}{note}); "
            f"{missing_phrase_tr(missing_essentials)} girilmedi."
        )
    elif balance_known:
        label = "son bilinen bakiye" if balance_stale else "bakiye"
        sentence_1 = (
            f"Radardaki kalemlere göre bu hafta kasada büyük bir hareket görünmüyor "
            f"({label}: {_fmt(end_balance_cents, currency)}{note})."
        )
    elif move:
        sentence_1 = (
            f"Bu hafta radarda {move}; başlangıç bakiyeniz bilinmiyor, "
            f"bu yüzden hafta sonu bakiyesi hesaplanamadı."
        )
    else:
        sentence_1 = (
            "Bu hafta radarda net bir nakit hareketi görünmüyor; başlangıç bakiyeniz bilinmiyor."
        )

    if balance_known and not balance_stale and late_cents:
        who = late_names[0] if len(late_names) == 1 else ", ".join(late_names)
        customer = "müşteriden" if len(late_names) == 1 else "müşterilerden"
        sentence_1 += (
            f" Bu girişin {_fmt(late_cents, currency)} tutarındaki kısmı, şu an {late_days} gün gecikmesi olan {customer} ({who}); "
            f"radar bu faturayı vadesinde gelecekmiş gibi sayıyor. O tutar gelmezse hafta sonu bakiyesi "
            f"{_fmt(end_balance_cents - late_cents, currency)} olur."
        )
    if balance_known and week_estimated_share > ESTIMATED_MAJORITY:
        sentence_1 += " Bu haftaki girişlerin çoğu tahmini tarihlere dayanıyor."
    # Held documents are in no radar figure above: a material queue is said in the headline.
    sentence_1 += held_caveat

    # Sentence 2: Approaching Critical Liability
    if approaching_amount_cents > 0 and approaching_date:
        estimated = "tahmini " if approaching_estimated else ""
        sentence_2 = (
            f"Bu haftanın en kritik yükümlülüğü, {approaching_date} vadeli "
            f"{estimated}{_fmt(approaching_amount_cents, currency)} tutarındaki {approaching_title} ödemesidir."
        )
    else:
        # "No tax shown" is not reassurance while no tax was entered: say that it was not entered.
        sentence_2 = (
            "Radarda bu hafta vadesi gelen bir ödeme görünmüyor; vergi girilmedi."
            if missing_essentials is None or "tax" in missing_essentials
            else "Radarda bu hafta vadesi gelen bir vergi veya büyük tedarikçi ödemesi görünmüyor."
        )

    # Sentence 3: Single Most Important Action
    if action_amount_cents > 0 and action_title:
        sentence_3 = " ".join(
            filter(
                None,
                (
                    (
                        f"Bu hafta radarda öne çıkan kalem: {action_title.replace(': ', ' — ', 1)} ({action_detail.rstrip('.')})."
                        if action_week <= 1
                        # The item belongs to a later week (where the cash first goes below zero): it is not "this week's".
                        else f"Radarda ilk açık {action_week}. haftada görünüyor, bu haftanın kalemi değil: "
                        f"{action_title.replace(': ', ' — ', 1)} ({action_detail.rstrip('.')})."
                    ),
                    gap_context,
                    inflow_note,
                ),
            )
        )
    elif not balance_known:
        sentence_3 = (
            "Başlangıç bakiyesi bilinmediği için nakit açığı hesaplanamadı; "
            "bakiye sütunu olan bir banka ekstresi yüklenene kadar hesaplanmaz."
        )
    elif balance_stale:
        sentence_3 = "Güncel bir ekstre olmadan bu hafta için nakit açığı yargısı verilemez; güncel ekstre yüklenene kadar verilmez."
    elif history_only:
        sentence_3 = (
            "Girilmiş bir ödeme ya da alacak olmadığı için bu hafta bir nakit açığı yargısı verilmiyor; "
            "kira, maaş, vergi gibi ödemeler girilirse tablo değişir."
        )
        if not_included:
            items = "; ".join(lower_first(x).replace(": ", " — ", 1) for x in not_included)
            sentence_3 += f" Radara dahil değil: {items}."
    elif missing_essentials:
        sentence_3 = (
            f"Girilen kalemlere göre bu hafta bir nakit açığı görünmüyor; {missing_phrase_tr(missing_essentials)} girilmedi, "
            "girilirse tablo değişir."
        )
        if horizon_estimated_share > ESTIMATED_MAJORITY:
            sentence_3 += " Beklenen girişlerin çoğu tahmine dayandığı için bu kesin değildir."
        if not_included:
            items = "; ".join(lower_first(x).replace(": ", " — ", 1) for x in not_included)
            sentence_3 += f" Radara dahil değil: {items}."
    else:
        sentence_3 = "Radardaki kalemlerle bu hafta nakit açığı görünmüyor."
        if horizon_estimated_share > ESTIMATED_MAJORITY:
            sentence_3 += " Beklenen girişlerin çoğu tahmine dayandığı için bu kesin değildir."
        if not_included:
            # Only the first letter of an item is lowered (Turkish aware, acronyms kept: SGK, TRY, KDV);
            # an item's own ": " would read as a second sentence run on, so it becomes a dash.
            items = "; ".join(lower_first(x).replace(": ", " — ", 1) for x in not_included)
            sentence_3 += f" Radara dahil değil: {items}."

    return sentence_1, sentence_2, sentence_3


def unanswered_match_note(bank_matched: list[dict[str, Any]], currency: str | None) -> str:
    """Said next to the week's end balance when it still counts invoices a bank movement may already have paid.

    Only the matches counted in this week (`week == 0`); receivables and payables stay separate amounts; no likelihood
    is stated and no second balance is computed: confirming a match is what removes the amount."""
    mine = [m for m in bank_matched if m.get("week") == 0]
    if not mine:
        return ""
    inflow = sum(int(m["amount_cents"]) for m in mine if m["direction"] == "receivable")
    outflow = sum(int(m["amount_cents"]) for m in mine if m["direction"] != "receivable")
    parts = [x for x in (f"{_fmt(inflow, currency)} alacak" if inflow else "", f"{_fmt(outflow, currency)} borç" if outflow else "") if x]
    return (
        f"Bu haftanın bakiyesi, bankada eşleşme önerisi bekleyen {' ve '.join(parts)} tutarını da sayıyor; "
        "ödeme banka bakiyesinde zaten olabilir, bu yüzden iki kez sayılmış olabilir. Eşleşmeyi onaylarsanız bu tutar çıkarılır."
    )

