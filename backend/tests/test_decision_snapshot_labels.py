"""A decision's before / after reads in Turkish on the screen and in the export, never as the record's raw keys.

Guards: every key the code freezes into a snapshot has a word or is knowingly left out; every outcome code the code
records has a word; a coded value with no word becomes a neutral phrase; an amount carries one currency mark.
"""
from __future__ import annotations

import re
from pathlib import Path

from app.services.decision_history_labels import (
    KIND_LABELS,
    OUTCOME_LABELS,
    UNKNOWN_KIND,
    UNKNOWN_OUTCOME,
    kind_label,
    outcome_label,
)
from app.services.decision_snapshot_labels import (
    CODED_KEYS,
    FIELD_LABELS,
    UNKNOWN_VALUE,
    VALUE_LABELS,
    snapshot_lines,
    tr_amount,
)

APP = Path(__file__).resolve().parents[1] / "app"

# Keys the code freezes into a snapshot that are NOT words for a person: ids, hashes, tokens, lists of internals.
# A new key must be given a word in FIELD_LABELS or be added here on purpose.
LEFT_OUT = frozenset({
    "a", "b", "acknowledged_rows_left_out", "open_item", "affected_users", "agents_with_results", "alias_token", "awaiting_review",
    "balance_reverifications", "bank", "batch", "basis_text", "break_glass", "canonical_token", "certifier_role", "cidrs",
    "column_mapping", "confirmed_previous", "content_hash", "currency", "deadline_72h", "discovered_at", "email",
    "execute_after", "focus_mode", "hesap_kodu", "identity", "in_id", "initiated_by", "keyword",
    "answered_as_lump", "names_hidden", "out_id", "pseudonym", "reason", "reasons", "repointed", "repointed_from",
    "send_to_smmm", "signature", "signature_hash", "source_record_id", "statements_confirmed", "totals",
    "version", "view_rule_only",
})


def _snapshot_keys() -> set[str]:
    keys: set[str] = set()
    for path in APP.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"\b(?:before|after)\s*=\s*\{", text):
            depth, i = 1, m.end()
            while i < len(text) and depth:
                depth += (text[i] == "{") - (text[i] == "}")
                i += 1
            keys.update(re.findall(r'"([a-z_0-9]+)"\s*:', text[m.end():i]))
    return keys


def test_every_frozen_key_has_a_word_or_is_left_out_on_purpose():
    unknown = sorted(_snapshot_keys() - set(FIELD_LABELS) - LEFT_OUT)
    assert not unknown, f"snapshot keys with no Turkish word in decision_snapshot_labels.FIELD_LABELS (or LEFT_OUT here): {unknown}"


def test_every_recorded_outcome_has_a_word():
    recorded: set[str] = set()
    for path in APP.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "record_decision" not in text:
            continue
        recorded.update(re.findall(r'outcome\s*=\s*"([a-z_]+)"', text))
    missing = sorted(recorded - set(OUTCOME_LABELS))
    assert not missing, f"outcomes recorded by the code with no word in OUTCOME_LABELS: {missing}"


def test_unknown_codes_become_a_neutral_phrase_never_the_code():
    assert kind_label("nobody_knows_this") == UNKNOWN_KIND
    assert outcome_label("zz_unknown") == UNKNOWN_OUTCOME
    assert "nobody" not in kind_label("nobody_knows_this")
    assert "_" not in UNKNOWN_KIND + UNKNOWN_OUTCOME
    assert all(KIND_LABELS.values())
    assert all(OUTCOME_LABELS.values())


def test_the_record_reads_in_words_not_in_keys():
    lines = snapshot_lines({
        "action_type": "early_collection", "status": "awaiting_review", "verification": "owner_stated",
        "action_amount_cents": 745_000, "currency": "USD", "action_title": "Mavi AŞ'den tahsilat",
        "signature_hash": "abc", "internal_note": "x",
    })
    assert lines == [
        "Eylem türü: Erken tahsilat", "Durum: İnceleme bekliyor", "Doğrulama: Sahibi bildirdi",
        "Önerilen tutar: 7.450,00 USD", "Eylem: Mavi AŞ'den tahsilat",
    ]
    text = "; ".join(lines)
    for raw in ("action_type", "early_collection", "awaiting_review", "owner_stated", "status:"):
        assert raw not in text


def test_a_coded_value_without_a_word_is_said_as_unknown():
    assert snapshot_lines({"status": "some_new_state"}) == [f"Durum: {UNKNOWN_VALUE}"]
    assert snapshot_lines({"role": "intern"}) == [f"Rol: {UNKNOWN_VALUE}"]
    assert set(FIELD_LABELS) >= CODED_KEYS


def test_an_amount_has_one_currency_mark_and_a_missing_currency_is_said():
    assert tr_amount(745_000, "usd") == "7.450,00 USD"
    assert tr_amount(-5_00, "TRY") == "-5,00 TRY"
    assert "₺" not in tr_amount(100, "TRY")
    assert "$" not in tr_amount(100, "USD")
    assert tr_amount(100, None) == "1,00 (para birimi bilinmiyor)"
    assert snapshot_lines({"amount_cents": 100}) == ["Tutar: 1,00 (para birimi bilinmiyor)"]


def test_every_value_label_is_turkish_text():
    assert all(v and v == v.strip() for v in VALUE_LABELS.values())
