"""What was asked and what was chosen, in words, for a decision of the history (prova 8, finding 4).

A history row used to say "Olası mükerrer kaydı" and a badge; a person reading it a week later could not tell which
question had been answered, or how. The question is the one the screen asked; the answer is the choice made, with what it
meant for the totals where that is a fact of the kind (a row kept separate counts, a row marked the same document does not).
A kind with no question of this sort (a setting, a briefing) returns (None, None): nothing is invented for it.
"""
from __future__ import annotations

from typing import Any

from app.services.decision_history_labels import outcome_label

_DUPLICATE = {
    "kept_separate": "Hayır, ayrı bir kayıt: toplamlarda sayıldı",
    "same_document": "Evet, aynı kayıt: ikinci kez sayılmadı",
}
_DUPLICATE_MANY = {
    "kept_separate": "Hayır, ayrı kayıtlar: {n} satır toplamlarda sayıldı",
    "same_document": "Evet, aynı kayıtlar: {n} satır ikinci kez sayılmadı",
}
_HELD_ROW = {
    "released": "Evet: toplamlara girdi",
    "corrected_released": "Evet, düzeltilerek: toplamlara girdi",
    "rejected": "Hayır: toplamlara girmedi",
}
# A row the system held as "opening balance or a real movement?": the person's "Devir bakiyesi" answer is stored as a rejection
# of the row (it enters no total), so what they CHOSE is read from the question the row was held with (`before.hold_reasons`).
_OPENING = {
    "opening_or_deposit": ("Bu satır dönem başı devir bakiyesi mi, yoksa gerçek bir giriş mi?", "gelir"),
    "opening_or_withdrawal": ("Bu satır dönem başı devir bakiyesi mi, yoksa gerçek bir çıkış mi?", "gider"),
    "opening_or_movement": ("Bu satır dönem başı devir bakiyesi mi, yoksa gerçek bir hareket mi?", "hareket"),
}
_OWN_TRANSFER = {
    "confirm": "Evet, kendi hesaplarım arasında aktarım: iki satır da toplamlara girmedi",
    "reject": "Hayır, aktarım değil: satırlar toplamlarda sayıldı",
}
_SETTLEMENT = {
    "confirmed": "Evet, ödeme bu kalemi kapattı: kalem haftalardan çıkarıldı",
    "rejected": "Hayır, ödeme bu kalemle ilgili değil: kalem haftalarda sayılmaya devam ediyor",
}
_DIRECTION = {"income": "Gelir", "expense": "Gider"}
_ACCOUNT = {"same": "Aynı hesap: tek hesap sayıldı", "different": "Farklı hesaplar: bakiyeleri ayrı hesap olarak sayıldı"}


def _opening_reason(before: dict[str, Any] | None) -> str | None:
    return next((r for r in ((before or {}).get("hold_reasons") or []) if r in _OPENING), None)


def outcome_text(kind: str, outcome: str, before: dict[str, Any] | None) -> str | None:
    """The word for the badge when the stored outcome ("rejected") is not what the person chose; None: the outcome's own word."""
    if kind == "held_row_resolution" and outcome == "rejected" and _opening_reason(before):
        return "Devir bakiyesi"
    return None


def question_answer(
    kind: str, outcome: str, after: dict[str, Any] | None, before: dict[str, Any] | None = None,
) -> tuple[str | None, str | None]:
    """(the question asked, the answer chosen) of one decision; (None, None) when the kind asks no question."""
    if kind == "held_row_resolution" and outcome == "rejected" and (reason := _opening_reason(before)):
        question, what = _OPENING[reason]
        return question, f"Devir bakiyesi olarak işaretlendi; {what} sayılmadı"
    if kind == "own_transfer" and outcome in _OWN_TRANSFER:
        return "Bu iki satır, kendi hesaplarınız arasındaki bir aktarım mı?", _OWN_TRANSFER[outcome]
    if kind == "settlement_match" and outcome in _SETTLEMENT:
        return "Bu banka hareketi bu kalemin ödemesi mi?", _SETTLEMENT[outcome]
    if kind == "base_currency_confirmation" and len(outcome) == 3 and outcome.isalpha():
        return "Şirketin para birimi hangisi?", f"{outcome.upper()} olarak onaylandı"
    if kind == "account_identity":
        names = [str(n) for n in ((after or {}).get("name_a"), (after or {}).get("name_b")) if n]
        which = f" ({' / '.join(names)})" if names else ""
        return f"Bu ekstreler aynı banka hesabına mı ait?{which}", _ACCOUNT.get(outcome, outcome_label(outcome))
    if kind == "duplicate_resolution" and outcome in _DUPLICATE and int((after or {}).get("rows") or 0) > 1:
        # One answer for several rows (a file's "same account" / "other account"): ONE entry that says how many rows.
        n = int((after or {}).get("rows") or 0)
        return "Bu dosyadaki satırlar, başka bir yüklemedeki satırların aynısı mı?", _DUPLICATE_MANY[outcome].format(n=n)
    if kind == "duplicate_resolution" and outcome in _DUPLICATE:
        return "Bu satır, başka bir yüklemedeki satırın aynısı mı?", _DUPLICATE[outcome]
    if kind == "file_direction_answer":
        return "Bu dosyadaki tutarların yönü (giriş / çıkış) nasıl okunsun?", outcome_label(outcome)
    if kind == "held_row_resolution" and outcome in _HELD_ROW:
        # The direction a person chose is part of the answer: "Evet, düzeltilerek: toplamlara girdi · Yön: Gelir".
        chosen = _DIRECTION.get(str((after or {}).get("type") or ""))
        return "Bekleyen satır toplamlara girsin mi?", _HELD_ROW[outcome] + (f" · Yön: {chosen}" if chosen else "")
    if kind == "held_run_release":
        return "Onay bekleyen analiz tamamlansın mı?", outcome_label(outcome)
    return None, None
