# ruff: noqa: F811
"""Pilot rehearsal 4 (2026-12-18): what a person reads must name the file and state only what the evidence carries.

Rows are the rehearsal's own files (tests/fixtures/prova2), read by the real ingest, worker and ledger. The runs are
called directly: no queue and no broker is involved.
"""
from __future__ import annotations

import pytest

from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401  (shared client fixture)
from tests.test_prova2_guven import env, kuyruk, yukle  # noqa: F401

pytestmark = pytest.mark.real_currency


async def test_a_held_company_view_names_the_file_it_was_computed_after(env):
    client, headers, _, _ = env
    await yukle(env, "banka-tl-ekstre.csv")
    await yukle(env, "acik-alacaklar.csv")
    queue = await kuyruk(client, headers)
    assert [(q["agent_type"], q["source_file"]) for q in queue] == [("cfo", "acik-alacaklar.csv")]


# ── 9. two statements of one account that end the same day ──────────────────────────────────────────────────────

def _rec(job_id: str, name: str, closing: int, opening: int | None, start: str = "2026-12-18", end: str = "2026-12-18"):
    return {"job_id": job_id, "filename": name, "date": end, "balance_cents": closing, "currency": "TRY", "basis": "known",
            "reason": None, "identity": "iban:TR99", "extent": {"start": start, "end": end, "opening_cents": opening,
                                                                  "closing_cents": closing}}


def test_the_statement_that_opens_on_the_others_closing_balance_gives_the_balance():
    from app.services.bank_accounts import latest_statement

    ek = _rec("z-first", "banka-tl-ek.csv", 38_109_950, 36_229_950, start="2026-12-16")
    ek2 = _rec("a-second", "banka-tl-ek2.csv", 39_290_400, 38_109_950)       # opens where ek closed: it comes after
    for order in ([ek, ek2], [ek2, ek]):                                   # the answer does not depend on the order or on the ids
        picked, note = latest_statement(order)
        assert (picked["filename"], note) == ("banka-tl-ek2.csv", None)


def test_same_day_statements_nothing_links_are_not_picked_silently():
    from app.services.bank_accounts import latest_statement

    a = _rec("b", "a.csv", 40_000_000, 39_000_000)
    b = _rec("a", "b.csv", 39_500_000, 39_100_000)
    for order in ([a, b], [b, a]):
        picked, note = latest_statement(order)
        assert picked["balance_cents"] == 39_500_000                       # the lower one: cash is not overstated
        assert note and "2 ekstre 2026-12-18 günü bitiyor" in note and "a.csv" in note and "b.csv" in note
    same = latest_statement([_rec("x", "s.csv", 100, 50), _rec("y", "t.csv", 100, 50)])
    assert same[1] is None and same[0]["filename"] == "s.csv"              # one fact in two files: no disagreement


def test_an_account_with_disagreeing_same_day_statements_says_so_and_is_not_known():
    from app.services.bank_accounts import _account

    a = _rec("b", "a.csv", 40_000_000, 39_000_000)
    b = _rec("a", "b.csv", 39_500_000, 39_100_000)
    entry = _account([a, b], "2026-12-18", 5, {})
    assert entry["balance_cents"] == 39_500_000 and entry["basis"] == "assumed"
    assert "farklı bakiye gösteriyor" in entry["basis_note"]
    clear = _account([_rec("f", "ek.csv", 38_109_950, 36_229_950, start="2026-12-16"), _rec("s", "ek2.csv", 39_290_400, 38_109_950)],
                     "2026-12-18", 5, {})
    assert clear["balance_cents"] == 39_290_400 and clear["basis"] == "known" and clear["basis_note"] is None


# ── 6. currency: the preview and the card agree; assumed currency is said on the file's result ───────────────────

def test_the_preview_counts_only_rows_a_question_will_come_for():
    from app.api.veri_onizleme import _para

    held = [{"currency": None}] * 6
    assert _para([], held, None)["belirtilmemis_satir"] == 6                 # unconfirmed company currency: the card asks
    taken = [{"currency": "TRY", "currency_assumed": True}] * 6
    para = _para(taken, [], "TRY")
    assert (para["belirtilmemis_satir"], para["varsayilan_uygulanan"], para["taban_onayli"]) == (0, 6, "TRY")
    assert para["durum"] == "belirtilmemis"


def test_the_file_result_says_which_currency_was_assumed():
    from app.services.ingest.summary import ingest_summary

    rows = [{"currency": "TRY", "currency_assumed": True}] * 3 + [{"currency": "USD"}]
    out = ingest_summary(rows, {"new": 0}, {"read": 4})
    assert out["currency_assumed"] == 3 and out["currency_assumed_codes"] == ["TRY"]
    assert ingest_summary([{"currency": "TRY"}], {"new": 0}, {"read": 1})["currency_assumed_codes"] == []


def test_the_remembered_direction_list_never_falls_back_to_the_formats_internal_signature():
    from app.services.held_direction import describe_mapping

    class M:
        id, signature, reason, answer, columns, identity, standing = "1", "c3f7c462b551b825876986ce", "sign_unconfirmed", "sign_correct", "", None, False
        created_at = flagged_at = None
        flagged_note = None

    assert describe_mapping(M())["columns"] == ""      # the page words an empty name as "Adı kayıtlı olmayan ekstre biçimi"


async def test_a_held_run_tells_the_page_not_to_ask_for_a_report_that_does_not_exist(env):
    from app.api.analysis import _no_dashboard_yet
    from app.models.analysis_job import AnalysisJob, JobStatus

    def job(status, meta):
        return AnalysisJob(id="x", org_id="o", status=status, filename="f.csv", result_metadata=meta)

    assert _no_dashboard_yet(job(JobStatus.AWAITING_REVIEW, {"ingest": {"held": 4, "processed": 0}}))
    assert not _no_dashboard_yet(job(JobStatus.AWAITING_REVIEW, {"ingest": {"held": 1, "processed": 5}}))   # it computed something
    assert not _no_dashboard_yet(job(JobStatus.COMPLETED, {"ingest": {"held": 0, "processed": 5}}))
