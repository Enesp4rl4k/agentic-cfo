"""Pazartesi Bülteni (Monday Morning Briefing) & Anti-Hallucination Gate.

Plan v10 §4 (O4) & Plan v11 Faz 3:
1. Deterministik 3 cümlelik kural:
   - Cümle 1: Radardaki net değişim ve hafta sonu bakiye tahmini.
   - Cümle 2: Bu haftanın en kritik yaklaşan yükümlülüğü (vergi, çek, büyük tedarikçi).
   - Cümle 3: En önemli tek eylem (tahsilatı öne çek, ödeme ertele, finansman).
2. Uydurma Sayı = 0 Doğrulayıcı Katmanı:
   - Sayılar defter ve radardan deterministik çıkarılır.
   - LLM anlatısı üretilirse bağımsız doğrulayıcı her sayıyı kaynakla denetler.
   - Uyuşmayan tek bir sayı bile varsa LLM metni reddedilir, deterministik şablon devreye girer.
3. Bültenden Aksiyona Karar Kaydı:
   - Patronun "Yaptım / Ertele / Gerek Yok" yanıtı DecisionLog modeline makinece doğrulanabilir
     beklenti ve sonuç alanlarıyla işlenir.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_today
from app.core.turkish import fold, lower_first
from app.models.decision import DecidedVia, DecisionKind
from app.models.decision_log import DecisionLog
from app.services import briefing_answer, decisions
from app.services import briefing_state as bstate
from app.services.briefing_answer import existing_log, key_for, same_answer, statement_target
from app.services.briefing_held import held_caveat, held_only_sentence
from app.services.briefing_numbers import _date_parts, verify_narrative_numbers
from app.services.briefing_promises import frozen_promises, promise_section, shown_text
from app.services.briefing_references import frozen_references, item_ref
from app.services.briefing_text import balance_note as _balance_note
from app.services.briefing_text import tr_date as _tr_date
from app.services.cash_radar import _fmt, compute_cash_radar
from app.services.radar_runway_note import with_notes
from app.services.radar_verdict import STALE, stale_sentence
from app.services.runway import runway_line


class BriefingNeedsAnalysis(Exception):
    """The organisation has no completed analysis for a decision to belong to."""


class BriefingNoAction(Exception):
    """The briefing proposes nothing, so there is nothing for a person to answer."""


@dataclass(frozen=True)
class MondayBriefing:
    briefing_id: str
    org_id: str
    week_start: str
    week_end: str
    starting_cash_cents: int | None
    net_change_cents: int
    end_balance_cents: int
    approaching_title: str
    approaching_amount_cents: int
    approaching_date: str | None
    action_type: str
    action_title: str
    action_detail: str
    action_amount_cents: int
    sentence_radar: str
    sentence_obligation: str
    sentence_action: str
    full_text: str
    # The text shown is always verified: a candidate the gate rejects is replaced by
    # the deterministic template, and `fallback_used` says that happened.
    verified: bool = True
    fallback_used: bool = False
    # Whether the bank balance is a proven figure. Without it the briefing says so
    # instead of stating a balance.
    balance_known: bool = True
    # Whether there is anything to say. A company with no balance and no items gets
    # no briefing rather than a made-up calm week.
    has_data: bool = True
    # Which statement the balance comes from and whether it is too old to call "now".
    balance_as_of: str | None = None
    balance_age_days: int = 0
    balance_stale: bool = False
    # The measured runway (`app.services.runway`, the forecast's own computation), or that there is none:
    # `runway_line` is the sentence the briefing carries (a critical or low (attention) one is its first); `runway_months` is
    # None unless the runway was measured; `runway_basis` is "assumed" when it rests on an assumption.
    runway_status: str = "no_balance"
    runway_months: float | None = None
    runway_level: str | None = None
    runway_cash_gone: bool = False   # the balance is already at or below zero ("nakit bitmiş", not "1 aydan az")
    runway_attention: bool = False   # low (<= RUNWAY_ATTENTION_MONTHS), known or assumed: said first
    runway_basis: str | None = None
    runway_line: str = ""
    # The part of the week's inflow that comes from a customer who is overdue right now, still counted on its due date
    # (the radar has no better day), and the week-end balance without it. 0 / [] / None when no inflow rests on one.
    late_payer_inflow_cents: int = 0
    late_payer_days: int = 0
    late_payer_names: list[str] = field(default_factory=list)
    end_balance_without_late_cents: int | None = None
    # A digest of everything above. The owner answers the briefing they saw; the
    # answer carries this back, and a briefing whose figures moved in between
    # (a new upload, a settled invoice) is not the one they answered.
    fingerprint: str = ""
    # The open items the action is about, as they stood (see briefing_references); empty when it names none.
    action_items: list[dict[str, Any]] = field(default_factory=list)
    # What the briefing can honestly say (`app.services.briefing_state`) and where to go to fix what is missing.
    # `action_type` is "none" (no title, no amount) in every state that has nothing to answer.
    state: str = "computed"
    upload_path: str | None = None
    # "guncelleniyor" while an upload's ledger write is still running, "takildi" when it is owed but stuck
    # (failed or lost); None otherwise. Said on the screen instead of "no balance".
    ledger_update: str | None = None
    # The customers' promised days (`briefing_promises`); not in the fingerprint, which guards the action answered.
    promises: dict[str, Any] | None = None
    # What the owner already answered for THIS action (`current_answer`); not in the fingerprint. The screen shows it
    # instead of asking again; None until an answer is recorded for this very action.
    answer: dict[str, Any] | None = None
    # The newest answer given this week to a DIFFERENT action (`previous_answer`): history, shown as such, never as this
    # action's answer. Not in the fingerprint.
    previous_answer: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def briefing_fingerprint(briefing: MondayBriefing) -> str:
    import hashlib
    import json

    shown = {k: v for k, v in asdict(briefing).items() if k not in ("fingerprint", "promises", "answer", "previous_answer")}
    payload = json.dumps(shown, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


OWNER_STATED_DONE_LABEL = "Yaptım (sahibi yaptığını bildirdi)"
_STATEMENT_OUTCOME = {"done": "reported_done", "deferred": "deferred", "dismissed": "dismissed"}


class BriefingChanged(Exception):
    """The briefing's figures are not the ones the owner answered."""


# More than this share of the inflow resting on estimates is "mostly estimated".
ESTIMATED_MAJORITY = 0.5

def _inflow_estimated_share(splits: list[Any]) -> float:
    """The part of the money coming in that rests on an estimate or an assumption."""
    total = sum(x.known_cents + x.estimated_cents + x.assumed_cents for x in splits)
    if total <= 0:
        return 0.0
    return sum(x.estimated_cents + x.assumed_cents for x in splits) / total


COLLECTION_ORDER_RULE = "Sıra: önce en büyük tutar, eşitse en çok gün geciken."


def _days_late(row: dict[str, Any], anchor: date) -> int:
    due = row.get("due_date")
    return max(0, (anchor - date.fromisoformat(str(due)[:10])).days) if due else 0


def overdue_call_order(overdue: list[dict[str, Any]], anchor: date) -> list[dict[str, Any]]:
    """The overdue receivables in the order to call: the largest amount first, then the most days late.

    One rule, said on the screen (`COLLECTION_ORDER_RULE`). No score, no probability: two numbers the owner can see.
    """
    return sorted(overdue, key=lambda r: (-int(r["amount_cents"]), -_days_late(r, anchor), str(r.get("counterparty") or "")))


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
    elif balance_known:
        label = "son bilinen bakiye" if balance_stale else "bakiye"
        sentence_1 = (
            f"Bu hafta nakit pozisyonunuzda önemli bir net hareket beklenmemektedir "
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
        customer = ("müşteriden" if len(late_names) == 1 else "müşterilerden")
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
        sentence_2 = (
            f"Bu haftanın en kritik yükümlülüğü, {approaching_date} vadeli "
            f"{_fmt(approaching_amount_cents, currency)} tutarındaki {approaching_title} ödemesidir."
        )
    else:
        sentence_2 = (
            "Radarda bu hafta vadesi gelen bir vergi veya kritik tedarikçi ödemesi görünmüyor."
        )

    # Sentence 3: Single Most Important Action
    if action_amount_cents > 0 and action_title:
        sentence_3 = " ".join(filter(None, (f"Bu haftanın en önemli tek eylemi: {action_title} ({action_detail}).", gap_context, inflow_note)))
    elif not balance_known:
        sentence_3 = (
            "Başlangıç bakiyesi bilinmediği için nakit açığı hesaplanamadı; "
            "son banka ekstrenizi yükleyin."
        )
    elif balance_stale:
        sentence_3 = "Güncel bir ekstre olmadan bu hafta için nakit açığı yargısı verilemez; güncel ekstreyi yükleyin."
    else:
        sentence_3 = "Radarda görünen kalemlerle bu hafta acil bir nakit açığı eylemi gerekmiyor."
        if horizon_estimated_share > ESTIMATED_MAJORITY:
            sentence_3 += " Beklenen girişlerin çoğu tahmine dayandığı için bu kesin değildir."
        if not_included:
            # Only the first letter of an item is lowered (Turkish aware, acronyms kept: SGK, TRY, KDV);
            # an item's own ": " would read as a second sentence run on, so it becomes a dash.
            items = "; ".join(lower_first(x).replace(": ", " — ", 1) for x in not_included)
            sentence_3 += f" Radara dahil değil: {items}."

    return sentence_1, sentence_2, sentence_3


async def assemble_monday_briefing(
    db: AsyncSession,
    org_id: str,
    anchor_date: date | None = None,
    candidate_narrative: str | None = None,
) -> MondayBriefing:
    """Assemble a deterministic 3-sentence Monday morning briefing from the company's ledger and radar."""
    anchor = anchor_date or business_today()
    radar = await compute_cash_radar(db, org_id, anchor_date=anchor)

    week_1 = radar.weeks[0] if radar.weeks else None
    week_start = week_1.start_date if week_1 else anchor.isoformat()
    week_end = week_1.end_date if week_1 else (anchor + timedelta(days=6)).isoformat()
    starting_cash = radar.starting_cash_cents
    net_change = week_1.net_cents if week_1 else 0
    end_balance = week_1.end_balance_cents if week_1 else (starting_cash or 0)

    # Find most critical approaching liability in week 1
    payables = week_1.payables if week_1 else []
    top_payable = max(payables, key=lambda p: p["amount_cents"]) if payables else None

    if top_payable:
        approaching_title = (
            top_payable.get("counterparty") or top_payable.get("description") or "Ödeme"
        )
        approaching_amount = top_payable["amount_cents"]
        approaching_date = top_payable.get("expected_date") or top_payable.get("due_date")
    else:
        approaching_title = ""
        approaching_amount = 0
        approaching_date = None

    # Top single action
    action_items: list[dict[str, Any]] = []
    gap_context = ""
    overdue_order = overdue_call_order(list(radar.overdue_receivables), anchor)
    if overdue_order:
        # Money already owed and late comes before any projection: who to call first, by one rule shown beside it.
        first = overdue_order[0]
        days = _days_late(first, anchor)
        name = first.get("counterparty") or "Müşteri"
        action_type = "collection_followup"
        action_title = f"Önce arayın: {name}"
        rest = "; ".join(
            f"{r.get('counterparty') or 'Müşteri'} {_fmt(r['amount_cents'], radar.currency)} ({_days_late(r, anchor)} gün)"
            for r in overdue_order[1:3]
        )
        action_detail = (
            f"{_fmt(first['amount_cents'], radar.currency)} tutarındaki alacak {days} gündür gecikmiş; "
            f"vadesi geçmiş {len(overdue_order)} alacak var. {COLLECTION_ORDER_RULE}"
            + (f" Sırada: {rest}." if rest else "")
        )
        action_amount = int(first["amount_cents"])
        action_items = [item_ref(first, "receivable", radar.currency)]
        if radar.shortfall and radar.verdict.get("state") != STALE:
            gap_context = f"Bağlam, bu haftanın işi değil: {radar.shortfall.driver}"
    # A gap computed from a balance that is too old is no verdict (`radar_verdict`): it proposes no action.
    elif radar.shortfall and radar.shortfall.actions and radar.verdict.get("state") != STALE:
        top_act = radar.shortfall.actions[0]
        action_type = top_act.get("type", "shortfall_action")
        action_title = top_act.get("title", "Nakit açığı önlemi")
        action_detail = top_act.get("detail", "")
        action_amount = top_act.get("amount_cents", radar.shortfall.shortfall_cents)
        action_items = list(top_act.get("items") or [])
    elif week_1 and week_1.receivables:
        top_rec = max(week_1.receivables, key=lambda r: r["amount_cents"])
        action_type = "collection_followup"
        action_title = f"Tahsilat takibi: {top_rec.get('counterparty') or 'Müşteri'}"
        action_detail = f"{_fmt(top_rec['amount_cents'], radar.currency)} tutarındaki alacağın zamanında tahsilatını teyit edin."
        action_amount = top_rec["amount_cents"]
        action_items = [] if top_rec.get("instrument") in ("recurring", "tax") else [item_ref(top_rec, "receivable", radar.currency)]
    else:
        action_type, action_title, action_detail, action_amount = bstate.NO_ACTION, "", "", 0

    opening = radar.opening_cash
    late_payer = late_payer_dependency(radar, anchor)
    caveat = held_caveat(radar, week_1.outflow_cents if week_1 else 0)
    s1, s2, s3 = _generate_deterministic_sentences(
        net_change_cents=net_change,
        end_balance_cents=end_balance,
        starting_cash_cents=starting_cash,
        approaching_title=approaching_title,
        approaching_amount_cents=approaching_amount,
        approaching_date=approaching_date,
        action_title=action_title,
        action_detail=action_detail,
        action_amount_cents=action_amount,
        not_included=radar.not_included,
        balance_as_of=opening.as_of if opening else None,
        balance_age_days=opening.age_days if opening else 0,
        balance_stale=opening.stale if opening else False,
        week_estimated_share=_inflow_estimated_share([week_1.inflow_basis] if week_1 else []),
        horizon_estimated_share=_inflow_estimated_share([w.inflow_basis for w in radar.weeks]),
        held_caveat=caveat,
        currency=radar.currency,
        inflow_note=(radar.inflow_scope or {}).get("text", "") if radar.shortfall and radar.verdict.get("state") != STALE else "",
        late_payer=late_payer,
        gap_context=gap_context,
    )
    # A company whose every document is held has an empty radar for a reason a person can fix:
    # saying "nothing to report" (or sending no briefing at all) would hide the queue.
    has_radar_data = (
        starting_cash is not None
        or any(w.receivables or w.payables for w in radar.weeks)
        or bool(radar.overdue_receivables)
        or radar.overdue_payables_cents > 0
        or radar.undated_receivables_cents > 0
        or radar.undated_payables_cents > 0
    )
    held_only = radar.held_documents is not None and not has_radar_data
    if held_only and radar.held_documents is not None:
        s1 = held_only_sentence(radar.held_documents, radar.currency)
    from app.services.review_continuation import sirket_defter_durumu

    ledger_update = await sirket_defter_durumu(db, org_id)
    state = bstate.classify(radar, has_radar_data=has_radar_data, held_only=held_only, ledger_update=ledger_update)
    if state == bstate.COMPUTED and action_type == bstate.NO_ACTION:
        # "Balanced" is said only when it was computed: a proven, fresh balance in a confirmed currency, no gap.
        action_type, action_title = "monitor", "Nakit takibi"
        action_detail = "Radardaki kalemlerle bu hafta nakit açığı görünmüyor."
    empty = bstate.empty_sentences(state, radar.held_open_invoices)  # nothing to compute from: say so, offer no action
    if empty:
        s1, s2, s3 = empty
    deterministic_full_text = " ".join(x for x in (s1, s2, s3) if x)
    if state in (bstate.STALE_BALANCE, bstate.CURRENCY_UNCONFIRMED):
        deterministic_full_text += f" {bstate.note_for(state)}"

    # If candidate narrative is provided (e.g. from LLM), run the anti-hallucination gate
    verified = True
    fallback_used = False
    final_text = deterministic_full_text

    if candidate_narrative and not held_only and not empty:  # a queue to answer, or nothing, is not narrated around
        allowed_amounts = {
            abs(net_change),
            abs(end_balance),
            abs(starting_cash) if starting_cash is not None else 0,
            approaching_amount,
            action_amount,
        }
        is_grounded = verify_narrative_numbers(
            candidate_narrative,
            allowed_amounts,
            allowed_plain=_date_parts(week_start, week_end, approaching_date),
        )
        if is_grounded:
            final_text = candidate_narrative.strip()
            # A narrative cannot lose the caveats the template would have carried.
            if opening and opening.stale:
                final_text += (
                    f" Not: bakiye {_tr_date(opening.as_of)} tarihli ekstreye dayanıyor "
                    f"({opening.age_days} gün önce); güncel olmayabilir."
                )
            if _inflow_estimated_share([w.inflow_basis for w in radar.weeks]) > ESTIMATED_MAJORITY:
                final_text += " Not: beklenen girişlerin çoğu tahmine dayanıyor."
            final_text += caveat
        else:
            # Rejection: fall back to the deterministic template.
            fallback_used = True
            final_text = deterministic_full_text

    runway = None if empty else radar.runway  # a company with nothing to compute from has no runway to state
    runway_text = with_notes(runway_line(runway), runway) if runway else ""
    if runway_text and runway and (runway["level"] == "critical" or runway.get("attention")):
        final_text = f"{runway_text} {final_text}"  # cash running out is the first thing said
    elif runway_text:
        final_text += f" {runway_text}"

    from app.services.awaiting_decisions import closing_note

    final_text += await closing_note(db, org_id, radar, bool(caveat) or held_only)
    has_data = has_radar_data or held_only

    briefing_id = f"brief_{org_id}_{anchor.strftime('%Y%W')}"

    briefing = MondayBriefing(
        briefing_id=briefing_id,
        org_id=org_id,
        week_start=week_start,
        week_end=week_end,
        starting_cash_cents=starting_cash,
        net_change_cents=net_change,
        end_balance_cents=end_balance,
        approaching_title=approaching_title,
        approaching_amount_cents=approaching_amount,
        approaching_date=approaching_date,
        action_type=action_type,
        action_title=action_title,
        action_detail=action_detail,
        action_amount_cents=action_amount,
        sentence_radar=s1,
        sentence_obligation=s2,
        sentence_action=s3,
        full_text=final_text,
        verified=verified,
        fallback_used=fallback_used,
        balance_known=starting_cash is not None,
        has_data=has_data,
        balance_as_of=opening.as_of if opening else None,
        balance_age_days=opening.age_days if opening else 0,
        balance_stale=opening.stale if opening else False,
        runway_status=runway["status"] if runway else "no_balance",
        runway_months=runway["runway_months"] if runway else None,
        runway_level=runway["level"] if runway else None,
        runway_attention=bool(runway and runway.get("attention")),
        runway_cash_gone=bool(runway and runway.get("cash_gone")),
        runway_basis=runway["basis"] if runway else None,
        runway_line=runway_text,
        late_payer_inflow_cents=late_payer[0],
        late_payer_days=late_payer[1],
        late_payer_names=late_payer[2],
        end_balance_without_late_cents=(end_balance - late_payer[0]) if late_payer[0] and starting_cash is not None else None,
        state=state,
        upload_path=None if state == bstate.COMPUTED else bstate.UPLOAD_PATH,
        ledger_update=ledger_update,
        action_items=action_items if action_type not in (bstate.NO_ACTION, "monitor") else [],
        promises=await promise_section(db, org_id, date.fromisoformat(week_start), date.fromisoformat(week_end)),
    )
    return replace(briefing, fingerprint=briefing_fingerprint(briefing))


async def record_briefing_response(
    db: AsyncSession,
    *,
    org_id: str,
    user_id: str,
    briefing: MondayBriefing,
    response: str,  # "done" | "deferred" | "dismissed"
    seen_fingerprint: str,
    note: str | None = None,
) -> DecisionLog:
    """Record owner's response to the Monday briefing into the DecisionLog.

    Responses:
    - 'done': Yaptım (action taken, e.g. collection accelerated or payment deferred)
    - 'deferred': Ertele (delayed action, decision stays open for tracking)
    - 'dismissed': Gerek Yok (action rejected by human owner)
    """
    valid_responses = {"done", "deferred", "dismissed"}
    if response not in valid_responses:
        raise ValueError(f"response must be one of {valid_responses}, got: {response}")
    if briefing.action_type == bstate.NO_ACTION or not briefing.action_title:
        raise BriefingNoAction(
            "Bu bültende yanıtlanacak bir eylem yok: şirketiniz için henüz yeterli veri yok. "
            "Önce banka ekstrenizi ve faturalarınızı yükleyin."
            if not briefing.has_data
            else "Bu bültende yanıtlanacak bir eylem yok; bir karar kaydı açılmadı."
        )
    key = key_for(briefing)
    earlier = await existing_log(db, org_id, briefing.briefing_id, key)
    if earlier is not None and same_answer(earlier, response, note):
        # The same answer again (a second click, a stale tab, a retry): what is recorded stays, nothing is added.
        return earlier
    if seen_fingerprint != briefing.fingerprint:
        raise BriefingChanged(
            "Bülten siz gördükten sonra değişti (yeni veri geldi). "
            "Güncel bülteni okuyup yeniden yanıtlayın."
        )

    # "Yaptım" is the owner's word, not a verified fact: nothing here has seen the payment.
    # The label says so wherever it is read, until a bank-statement line confirms it.
    response_labels = {
        "done": OWNER_STATED_DONE_LABEL,
        "deferred": "Ertele",
        "dismissed": "Gerek Yok",
    }

    # Find newest completed job for FK
    from app.models.analysis_job import AnalysisJob, JobStatus

    job = (
        await db.execute(
            select(AnalysisJob)
            .where(
                AnalysisJob.org_id == org_id,
                AnalysisJob.status == JobStatus.COMPLETED,
            )
            .order_by(AnalysisJob.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    if job is None:
        raise BriefingNeedsAnalysis(
            "Bu bülten için kayıt açılamıyor: şirketin tamamlanmış bir analizi yok."
        )
    job_id = job.id

    existing = earlier

    expected = {
        "source": "monday_briefing",
        "briefing_id": briefing.briefing_id,
        # Which action this answer was given for, and the id its statement is recorded under (one chain per action).
        "action_key": key,
        "statement_target": statement_target(briefing.briefing_id, key),
        "week_start": briefing.week_start,
        "action_type": briefing.action_type,
        "expected_amount_cents": briefing.action_amount_cents,
        "approaching_obligation_amount_cents": briefing.approaching_amount_cents,
        # What the owner was shown when they answered.
        "fingerprint": briefing.fingerprint,
        "shown_text": shown_text(briefing.full_text, briefing.promises),
        "promises_shown": frozen_promises(briefing.promises),
        "briefing_created_at": datetime.now(UTC).isoformat(),
        # What the action was about: the open items, their dates and amounts then (briefing_references).
        **frozen_references(briefing.action_type, briefing.action_items, briefing.week_start),
    }

    actual = {
        "owner_response": response,
        "owner_response_label": response_labels[response],
        "responded_at": datetime.now(UTC).isoformat(),
        "note": note,
        # A statement by the owner until a bank-statement line confirms it.
        "verification": "owner_stated" if response == "done" else None,
    }

    decision_status = "open" if response == "deferred" else "closed"

    if existing is not None:
        # `expected` stays as first snapshotted: what was expected is never rewritten.
        existing.chosen_option_id = f"briefing_{response}"
        existing.chosen_option_label = response_labels[response]
        existing.rationale = note
        existing.actual = actual
        existing.status = decision_status
        existing.outcome_note = note
        await db.flush()
        await _record_statement(db, org_id, user_id, briefing, response, note, key)
        return existing

    decision = DecisionLog(
        org_id=org_id,
        job_id=job_id,
        topic=f"Pazartesi Bülteni: {briefing.action_title}",
        chosen_option_id=f"briefing_{response}",
        chosen_option_label=response_labels[response],
        rationale=note,
        expected=expected,
        actual=actual,
        status=decision_status,
        outcome_note=note,
        created_by=user_id,
    )
    db.add(decision)
    await db.flush()
    await _record_statement(db, org_id, user_id, briefing, response, note, key)
    return decision


async def _record_statement(
    db: AsyncSession, org_id: str, user_id: str, briefing: MondayBriefing, response: str,
    note: str | None, key: str,
) -> None:
    """The owner's answer as a human statement in the decision record (same transaction).

    Answering again supersedes the earlier statement, so the record reads as a line."""
    standing, _ = await decisions.list_decisions(
        db, org_id, kind=DecisionKind.OWNER_STATEMENT.value, target_type="briefing",
        target_id=statement_target(briefing.briefing_id, key), current_only=True, limit=1,
    )
    await decisions.record_decision(
        db, org_id=org_id, kind=DecisionKind.OWNER_STATEMENT, target_type="briefing",
        target_id=statement_target(briefing.briefing_id, key), outcome=_STATEMENT_OUTCOME[response],
        decided_via=DecidedVia.HUMAN, decided_by=user_id, reason=note,
        evidence_refs=[
            {"type": "briefing", "id": briefing.briefing_id},
            {"type": "fingerprint", "id": briefing.fingerprint},
        ],
        after={
            "action_type": briefing.action_type, "action_title": briefing.action_title[:200],
            "action_amount_cents": briefing.action_amount_cents, "currency": briefing_answer.action_currency(briefing),
            "verification": "owner_stated" if response == "done" else None,
        },
        supersedes_id=standing[0].id if standing else None,
    )
