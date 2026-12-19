"""A decision's frozen before / after, in plain Turkish: the same words on the screen's lines and in the export file.

The record keeps machine keys and codes (`action_type: early_collection`, `status: awaiting_review`). A person reads
"Eylem türü: Erken tahsilat". Three rules, each with a test (`tests/test_decision_snapshot_labels.py`):

  - a key with a word here is written with it; a key without one is LEFT OUT, never written as its code;
  - a value of a coded field (status, kind of action, role...) is written with its word; a code with no word becomes
    `UNKNOWN_VALUE`, never the raw code;
  - an amount carries ONE currency mark: the amount and its currency are one phrase (`tr_amount`).
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

UNKNOWN_VALUE = "belirsiz"
YES, NO = "evet", "hayır"

# key -> the words a person reads. Keys not listed are not shown (ids, hashes, tokens, internals).
FIELD_LABELS: dict[str, str] = {
    "action_title": "Eylem",
    "action_type": "Eylem türü",
    "action_kind": "Eylem türü",
    "action": "İşlem",
    "action_amount_cents": "Önerilen tutar",
    "amount_cents": "Tutar",
    "status": "Durum",
    "durum": "Durum",
    "ledger_status": "Kayıt durumu",
    "verification": "Doğrulama",
    "direction": "Yön",
    "type": "Yön",  # a held row's direction (income | expense), before and after a person's answer
    "counterparty": "Karşı taraf",
    "vendor": "Tedarikçi",
    "customer": "Müşteri",
    "customer_a": "Müşteri (1)",
    "customer_b": "Müşteri (2)",
    "name_a": "Ad (1)",
    "name_b": "Ad (2)",
    "canonical_name": "Birleştirilen ad",
    "alias_name": "Eşlenen ad",
    "category": "Kayıt kategorisi",
    "due_date": "Vade tarihi",
    "instrument": "Belge türü",
    "number": "Numara",
    "tone": "Üslup",
    "mode": "Mod",
    "severity": "Önem",
    "role": "Rol",
    "acting_role": "Yetki",
    "source": "Kaynak",
    "answer": "Yanıt",
    "result": "Sonuç",
    "framework": "Çerçeve",
    "period": "Dönem",
    "reporting_period": "Dönem",
    "size_profile": "Şirket ölçeği",
    "basis": "Dayanak",
    "enabled": "Açık mı",
    "active": "Etkin mi",
    "confirmed": "Onaylandı mı",
    "standing": "Kalıcı kural mı",
    "hidden": "Gizli mi",
    "included": "Dahil mi",
    "remembered": "Hatırlanacak mı",
    "released": "Serbest bırakıldı mı",
    "executed": "Yürütüldü mü",
    "cancelled": "İptal edildi mi",
    "changed": "Değişti mi",
    "flipped": "Yönü çevrilen satır sayısı",
    "restored": "Geri yüklendi mi",
    "item_count": "Kalem sayısı",
    "rows": "Satır sayısı",
    "rows_to_review": "İncelenecek satır",
    "still_waiting_rows": "Bekleyen satır",
    "rule_count": "Kural sayısı",
    "onay_sayisi": "Onay sayısı",
}

# The keys whose value is a code (not a name or a number): written through VALUE_LABELS.
CODED_KEYS = frozenset({
    "action_type", "action_kind", "action", "status", "durum", "ledger_status", "verification", "direction",
    "type", "instrument", "tone", "mode", "severity", "role", "acting_role", "source", "answer", "result", "framework",
    "size_profile", "basis",
})
MONEY_KEYS = ("amount_cents", "action_amount_cents")
FLAG_KEYS = frozenset({
    "enabled", "active", "confirmed", "standing", "hidden", "included", "remembered", "released", "executed",
    "cancelled", "changed", "restored",
})

_OK = "Onaylandı"
VALUE_LABELS: dict[str, str] = {
    # what the briefing proposes
    "early_collection": "Erken tahsilat", "collection_followup": "Alacağı takip et", "defer_payment": "Ödemeyi ertele",
    "financing": "Finansman", "monitor": "Nakit takibi", "none": "Eylem yok", "shortfall_action": "Nakit açığı için eylem",
    "gap_item": "Kalem hakkında bilgi",
    # statuses
    "awaiting_review": "İnceleme bekliyor", "completed": "Tamamlandı", "pending": "Bekliyor", "running": "Sürüyor",
    "failed": "Başarısız", "open": "Açık", "closed": "Kapandı", "resolved": "Çözüldü", "confirmed": _OK,
    "rejected": "Reddedildi", "draft": "Taslak", "finalized": "Mühürlendi", "notified": "Bildirildi",
    "bekliyor": "Bekliyor", "onaylandi": _OK, "duzeltildi": "Düzeltildi", "reddedildi": "Reddedildi",
    "active": "Etkin", "excluded": "Dışarıda bırakıldı", "possible_duplicate": "Olası mükerrer",
    "approved": _OK, "released": "Serbest bırakıldı", "held": "Bekletildi", "proposed": "Önerildi",
    # what a figure rests on (`basis`): a balance chain that holds, or one taken on assumption; a forecast or a ledger read
    "known": "Kanıtlı", "assumed": "Varsayıma dayanıyor", "scenario": "Senaryo", "monte_carlo": "Olasılık simülasyonu",
    "ledger": "Defter kayıtları",
    # who said so
    "owner_stated": "Sahibi bildirdi", "bank_confirmed": "Banka hareketiyle doğrulandı", "verified": "Doğrulandı",
    # directions and documents
    "receivable": "Alacak", "payable": "Borç", "income": "Gelir", "expense": "Gider",
    "cheque": "Çek", "check": "Çek", "note": "Senet", "promissory_note": "Senet",
    # tone, ways of preparing
    "nazik": "Nazik", "net": "Net", "kararli": "Kararlı", "copied": "Kopyalandı", "mail_opened": "E-posta açıldı",
    "whatsapp_opened": "WhatsApp açıldı",
    # roles
    "owner": "Şirket sahibi", "admin": "Yönetici", "cfo": "Mali işler sorumlusu", "analyst": "Analist",
    "viewer": "Salt okur üye", "smmm": "Mali müşavir", "platform_operator": "Platform yöneticisi",
    # answers
    "same": "Aynı hesap", "different": "Farklı hesaplar", "only_income": "Hepsi gelir", "only_expense": "Hepsi gider",
    "mixed": "Karışık", "as_read": "Okunduğu gibi", "balance": "Bakiyeye göre", "inverted": "Ters çevrildi",
    "sign_correct": "İşaret doğru", "sign_inverted": "İşaret ters",
    # severity
    "low": "Düşük", "medium": "Orta", "high": "Yüksek", "critical": "Kritik",
    # size, frameworks, modes
    "micro": "Mikro", "small": "Küçük", "self_reported": "Kendi beyanı", "suggested_accepted": "Öneri kabul edildi",
    "sox_302": "SOX 302 bildirimi", "kvkk": "KVKK", "gdpr": "GDPR",
    "full": "Tam", "minimal": "En az veri", "off": "Kapalı",
}


def tr_amount(cents: int, currency: str | None) -> str:
    """`745000, "USD"` -> `7.450,00 USD`; no currency stated -> the bare number with a note.
    One mark, always: the code, never a symbol as well (a file is read outside the screen's formatting)."""
    whole, frac = divmod(abs(int(cents)), 100)
    number = f"{'-' if cents < 0 else ''}{whole:,}".replace(",", ".") + f",{frac:02d}"
    code = (currency or "").strip().upper()
    if not code:
        return f"{number} (para birimi bilinmiyor)"
    return f"{number} {code}"


def _yes_no(value: bool) -> str:
    return YES if value else NO


def _value_text(key: str, value: Any, currency: str | None) -> str | None:
    if key in MONEY_KEYS:
        return tr_amount(value, currency) if isinstance(value, int) and not isinstance(value, bool) else None
    if key in FLAG_KEYS:
        return _yes_no(value) if isinstance(value, bool) else None
    if key in CODED_KEYS:
        return VALUE_LABELS.get(str(value), UNKNOWN_VALUE)
    if isinstance(value, bool):
        return _yes_no(value)
    return str(value)


def snapshot_pairs(snapshot: Mapping[str, Any] | None) -> list[tuple[str, str]]:
    """(label, value) for every key of the snapshot that has words; nothing for the rest."""
    if not snapshot:
        return []
    currency = snapshot.get("currency") if isinstance(snapshot.get("currency"), str) else None
    out: list[tuple[str, str]] = []
    for key, value in snapshot.items():
        label = FIELD_LABELS.get(str(key))
        if label is not None and key == "type" and value is None:
            out.append((label, UNKNOWN_VALUE))  # the direction nobody could place is said as unknown, not left out
            continue
        if label is None or value is None or isinstance(value, dict | list):
            continue
        text = _value_text(str(key), value, currency)
        if text:
            out.append((label, text))
    return out


def snapshot_lines(snapshot: Mapping[str, Any] | None) -> list[str]:
    """`["Eylem türü: Erken tahsilat", "Doğrulama: Sahibi bildirdi"]`, in the snapshot's own order."""
    return [f"{label}: {value}" for label, value in snapshot_pairs(snapshot)]
