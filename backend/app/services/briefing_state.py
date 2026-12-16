"""What the Monday briefing can honestly say: the state it is in.

A calm "balanced week" is a judgement, so it may only be said when it was computed: a proven, not-stale
balance, a confirmed currency, and something in the radar. Every other state names what is missing and what
to upload, offers no action (an owner cannot "do" or "dismiss" nothing), and cannot be answered.

  ledger_updating    nothing in the ledger yet, but an upload's ledger write is still running
  no_data            nothing in the ledger and nothing waiting
  held_only          only documents waiting for a person's decision
  no_balance         items, but no proven starting balance: no balance, no "balanced"
  stale_balance      the balance is older than the limit: it may no longer be true
  currency_unconfirmed  several currencies and none chosen: there is no one currency to state a figure in
  computed           a proven balance over radar items: "balanced" may be said (when there is no gap)
"""
from __future__ import annotations

from typing import Any

LEDGER_UPDATING = "ledger_updating"
NO_DATA = "no_data"
HELD_ONLY = "held_only"
NO_BALANCE = "no_balance"
STALE_BALANCE = "stale_balance"
CURRENCY_UNCONFIRMED = "currency_unconfirmed"
COMPUTED = "computed"

UPLOAD_PATH = "/baglan"
NO_ACTION = "none"


def classify(radar: Any, *, has_radar_data: bool, held_only: bool, ledger_update: str | None) -> str:
    if held_only:
        return HELD_ONLY
    if not has_radar_data:
        return LEDGER_UPDATING if ledger_update == "guncelleniyor" else NO_DATA
    if radar.starting_cash_cents is None:
        return NO_BALANCE
    if radar.opening_cash is not None and radar.opening_cash.stale:
        return STALE_BALANCE
    if radar.base_state == "ambiguous":  # several currencies, none chosen: there is no one figure to state
        return CURRENCY_UNCONFIRMED
    return COMPUTED


def empty_sentences(state: str, held_invoices: dict[str, Any] | None = None) -> tuple[str, str, str] | None:
    """The three sentences of a briefing with nothing to compute from, or None when the radar's own are used."""
    if state == LEDGER_UPDATING:
        return (
            "Yüklediğiniz dosyanın kayıtları deftere yazılıyor; bu birkaç dakika sürebilir.",
            "",
            "Sayfayı biraz sonra yenileyin: bülten defter güncellendikten sonra hazırlanır.",
        )
    if state == NO_DATA and held_invoices:
        # Uploaded but waiting for their direction: "no data" would be a "no" about something that only awaits an answer.
        return (
            "Bülten hazırlanamadı: yüklediğiniz faturaların yönü sorusu cevabınızı bekliyor.",
            "",
            "Faturaların kimin ödeyeceği sorusunu yanıtlayın: bülten ondan sonra hazırlanır.",
        )
    if state == NO_DATA:
        return (
            "Bülten hazırlanamadı: şirketiniz için henüz veri yok.",
            "",
            "Başlamak için son banka ekstrenizi ve açık faturalarınızı yükleyin.",
        )
    return None


def note_for(state: str) -> str:
    """What the screen adds to a computed-from-less state; empty when the sentences already say it."""
    return {
        STALE_BALANCE: "Bakiye eski olduğu için bu hafta için bir yargı verilmiyor.",
        CURRENCY_UNCONFIRMED: "Şirketin para birimi seçilmediği için bu hafta için bir yargı verilmiyor.",
    }.get(state, "")
