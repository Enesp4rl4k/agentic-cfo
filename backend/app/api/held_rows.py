"""Rows the system would not book alone: list them, answer them, confirm the company currency.

GET    /held-rows[?job_id=]                 the caller's organisation's rows that wait for a person (any member)
GET    /held-rows/file-questions            files whose direction nobody could place: one question each (any member)
POST   /held-rows/release                   release as is, or corrected (type, currency, date, amount)
POST   /held-rows/reject                    discard
GET    /held-rows/transfer-proposals        pairs of movements that look like one transfer between own accounts (any member)
POST   /held-rows/transfer-proposals/answer owner or admin: confirm (both legs leave every figure) or reject (a decision)
GET    /held-rows/account-questions         statement pairs nothing links: "same bank account?" (any member)
POST   /held-rows/account-questions/answer  owner or admin: same account / different accounts (a decision)
POST   /held-rows/file-direction            answer a file's question once; applied to every row of the file
GET    /held-rows/currency-questions        files whose rows wait only for their currency: "Bu dosyadaki 27 satır TRY mi?" (any member)
POST   /held-rows/file-currency             answer it once: every row of the file gets the currency, released together (a decision each)
GET    /held-rows/currency-groups           files showing several accounts whose rows name no currency: one choice per account block (any member)
POST   /held-rows/currency-groups/answer    one currency for one block (or the whole file): chain checked first, released together (a decision each)
POST   /held-rows/currency-groups/undo      take such an answer back, all its rows or none
GET    /held-rows/direction-mappings        the answers remembered for this organisation's statement formats
DELETE /held-rows/direction-mappings/{id}   forget one: that format is asked again
GET    /org/base-currency                   the company currency and whether anyone confirmed it
POST   /org/base-currency                   owner or admin confirms it; rows held only for it are released

Every answer is a recorded decision (services/decisions.py). Scoped to the caller's
organisation: another organisation's rows are never listed, and ids that are not the
caller's organisation's answer 404.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import (
    DECIDER_ROLES,
    may_set_standing_rules,
    require_decider,
    require_decider_or_smmm,
    require_member,
    require_writer,
)
from app.api.auth import get_current_user
from app.database import get_db
from app.models.organization import Organization
from app.models.user import User
from app.services import (
    account_identity,
    base_currency,
    held_currency_blocks,
    held_currency_file,
    held_direction,
    held_rows,
)
from app.services.acting_role import acting_role
from app.services.ingest.currencies import is_currency_code
from app.services.ledger_base import rows_left_out_by_change

router = APIRouter()


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Kayıt bulunamadı.")


class HeldAction(BaseModel):
    ids: list[str] | None = None
    job_id: str | None = None
    reason: str | None = None          # a reason code, e.g. "currency_unknown"
    document_id: str | None = None
    # row id -> the fields a person fixed: type, currency, transaction_date, amount_cents
    corrections: dict[str, dict[str, Any]] | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    note: str | None = Field(default=None, max_length=1000)


class CurrencyConfirmation(BaseModel):
    currency: str = Field(min_length=3, max_length=3)
    # Changing a currency the ledger is already read in moves existing figures out of the headline: a person
    # says they know ("acknowledge_change"), the same way a decision names what it decides.
    acknowledge_change: bool = False


class FileDirectionAnswer(BaseModel):
    job_id: str
    file_key: str = Field(max_length=32)
    answer: str = Field(max_length=16)
    remember: bool = True
    # "Files with these headers and no account named are always answered so": an explicit standing rule, never inferred.
    standing: bool = False
    note: str | None = Field(default=None, max_length=1000)


class FileCurrencyAnswer(BaseModel):
    job_id: str = Field(min_length=1, max_length=36)
    currency: str = Field(min_length=3, max_length=3)


class CurrencyGroupAnswer(BaseModel):
    job_id: str = Field(min_length=1, max_length=36)
    group_no: int = Field(ge=0, le=500)    # 0: the whole file (no blocks could be told apart)
    currency: str = Field(min_length=3, max_length=3)


class CurrencyGroupUndo(BaseModel):
    decision_ids: list[str] = Field(min_length=1, max_length=5000)


def _org(user: User) -> str:
    if not user.org_id:
        raise HTTPException(status_code=400, detail="Bu işlem için bir şirket gerekli.")
    return str(user.org_id)


@router.get("/held-rows", dependencies=[Depends(require_member)])
async def list_held_rows(
    job_id: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = await held_rows.list_pending(db, _org(user), job_id)
    return {"data": {"count": len(rows), "rows": rows}, "error": None}


@router.get("/held-rows/file-questions", dependencies=[Depends(require_member)])
async def list_file_questions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    role = await acting_role(db, user)
    return {"data": {
        "files": await held_direction.list_questions(db, _org(user)),
        # Remembering an answer is a standing rule for that statement format: not every writer may.
        "can_remember": may_set_standing_rules(role),
    }, "error": None}


async def _answer(body: HeldAction, user: User, db: AsyncSession, *, release: bool) -> dict:
    try:
        out = await held_rows.resolve(
            db, _org(user), user_id=user.id, release=release, ids=body.ids, job_id=body.job_id,
            reason=body.reason, document_id=body.document_id, corrections=body.corrections,
            currency=body.currency, note=body.note,
        )
    except held_rows.CorrectionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except held_rows.UnknownRows as exc:
        raise _not_found() from exc
    return {"data": out, "error": None}


@router.post("/held-rows/release", dependencies=[Depends(require_writer)])
async def release_held_rows(
    body: HeldAction, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    return await _answer(body, user, db, release=True)


@router.post("/held-rows/reject", dependencies=[Depends(require_writer)])
async def reject_held_rows(
    body: HeldAction, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    return await _answer(body, user, db, release=False)


@router.post("/held-rows/file-direction", dependencies=[Depends(require_writer)])
async def answer_file_direction(
    body: FileDirectionAnswer, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    remember = body.remember and may_set_standing_rules(await acting_role(db, user))
    try:
        out = await held_direction.answer_file(
            db, _org(user), user.id, body.job_id, body.file_key, body.answer,
            remember=remember, note=body.note, standing=body.standing,
        )
    except held_rows.UnknownRows as exc:
        raise _not_found() from exc
    except (held_direction.AnswerError, held_rows.CorrectionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    out["remember_refused"] = bool(body.remember and not remember)
    return {"data": out, "error": None}


@router.get("/held-rows/currency-questions", dependencies=[Depends(require_member)])
async def list_currency_questions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    return {"data": {"files": await held_currency_file.list_questions(db, _org(user))}, "error": None}


@router.post("/held-rows/file-currency", dependencies=[Depends(require_writer)])
async def answer_file_currency(
    body: FileCurrencyAnswer, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    try:
        out = await held_currency_file.answer_file(db, _org(user), user.id, body.job_id, body.currency)
    except held_rows.UnknownRows as exc:
        raise _not_found() from exc
    except (held_currency_file.AnswerError, held_rows.CorrectionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"data": out, "error": None}


@router.get("/held-rows/currency-groups", dependencies=[Depends(require_member)])
async def list_currency_groups(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    return {"data": {"files": await held_currency_blocks.list_questions(db, _org(user))}, "error": None}


@router.post("/held-rows/currency-groups/answer", dependencies=[Depends(require_writer)])
async def answer_currency_group(
    body: CurrencyGroupAnswer, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    try:
        out = await held_currency_blocks.answer_group(db, _org(user), user.id, body.job_id, body.group_no, body.currency)
    except held_rows.UnknownRows as exc:
        raise _not_found() from exc
    except (held_currency_blocks.AnswerError, held_rows.CorrectionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"data": out, "error": None}


@router.post("/held-rows/currency-groups/undo", dependencies=[Depends(require_writer)])
async def undo_currency_group(
    body: CurrencyGroupUndo, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    try:
        out = await held_currency_blocks.undo(db, _org(user), user.id, body.decision_ids)
    except held_currency_blocks.AnswerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    from app.api.ledger import _refresh_view

    _refresh_view(_org(user))  # the company's view follows what the ledger counts
    return {"data": out, "error": None}


class AccountAnswer(BaseModel):
    answer: str = Field(max_length=16)  # same | different
    job_ids_a: list[str] = Field(min_length=1, max_length=200)
    job_ids_b: list[str] = Field(min_length=1, max_length=200)
    name_a: str | None = Field(default=None, max_length=80)
    name_b: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=1000)


@router.get("/held-rows/account-questions", dependencies=[Depends(require_member)])
async def list_account_questions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    from app.services.bank_accounts import proven_balances

    found = await proven_balances(db, _org(user))
    role = await acting_role(db, user)
    return {"data": {
        "count": len(found["questions"]), "questions": found["questions"],
        "can_decide": role in DECIDER_ROLES,
    }, "error": None}


@router.post("/held-rows/account-questions/answer", dependencies=[Depends(require_decider)])
async def answer_account_question(
    body: AccountAnswer, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    try:
        out = await account_identity.answer_for_file(
            db, _org(user), user.id, answer=body.answer, job_ids_a=body.job_ids_a,
            job_ids_b=body.job_ids_b, name_a=body.name_a, name_b=body.name_b, note=body.note,
        )
    except account_identity.AnswerRefused as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return {"data": out, "error": None}


class AccountUndo(BaseModel):
    decision_id: str = Field(min_length=1, max_length=36)


@router.post("/held-rows/account-questions/undo", dependencies=[Depends(require_decider)])
async def undo_account_answer(
    body: AccountUndo, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    """Owner or admin: take an answer back; the question is open again and the cash is what it was before the answer."""
    try:
        out = await account_identity.undo(db, _org(user), user.id, body.decision_id)
    except account_identity.AnswerRefused as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return {"data": out, "error": None}


@router.post("/held-rows/answers/undo", dependencies=[Depends(require_writer)])
async def undo_answer(
    body: AccountUndo, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    """Take back a held row's answer (released, corrected, rejected) or a "same row?" answer: the question is open
    again and every figure is what it was before. Refused (422, with the reason) when it cannot be exact."""
    from app.models.decision import Decision, DecisionKind
    from app.services import answer_undo

    org_id = _org(user)
    found = await db.get(Decision, body.decision_id)
    if found is None or str(found.org_id) != org_id:
        raise HTTPException(status_code=422, detail="Geri alınacak bir yanıt bulunamadı (başka bir şirkete ait ya da zaten geri alınmış).")
    if found.kind not in (DecisionKind.HELD_ROW_RESOLUTION.value, DecisionKind.DUPLICATE_RESOLUTION.value):
        raise HTTPException(status_code=422, detail="Bu karar türü geri alınamaz.")
    try:
        # Each undo writes its own `withdrawn` decision (answer_undo._withdraw -> record_decision), in this transaction.
        if found.kind == DecisionKind.HELD_ROW_RESOLUTION.value:
            out = await answer_undo.undo_row_answer(db, org_id, user.id, body.decision_id)
        else:
            out = await answer_undo.undo_duplicate_answer(db, org_id, user.id, body.decision_id)
    except answer_undo.UndoRefused as exc:
        await db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    from app.api.ledger import _refresh_view

    _refresh_view(org_id)  # the company's view follows what the ledger counts
    return {"data": out, "error": None}


class TransferAnswer(BaseModel):
    out_id: str = Field(min_length=1, max_length=36)
    in_id: str = Field(min_length=1, max_length=36)
    answer: str = Field(min_length=1, max_length=10)
    note: str | None = Field(default=None, max_length=1000)


@router.get("/held-rows/transfer-proposals", dependencies=[Depends(require_member)])
async def list_transfer_proposals(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    """Pairs of movements that look like one transfer between two of the company's own accounts."""
    from app.services import own_transfers

    found = await own_transfers.proposals(db, _org(user))
    role = await acting_role(db, user)
    return {"data": {"count": len(found), "proposals": found, "can_decide": role in DECIDER_ROLES}, "error": None}


@router.post("/held-rows/transfer-proposals/answer", dependencies=[Depends(require_decider)])
async def answer_transfer_proposal(
    body: TransferAnswer, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    """Owner or admin: confirm (neither leg counts as outflow or inflow) or reject (both stay). A decision."""
    from app.services import own_transfers

    try:
        out = await own_transfers.answer(
            db, _org(user), user.id, out_id=body.out_id, in_id=body.in_id, answer=body.answer, note=body.note,
        )
    except own_transfers.AnswerRefused as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return {"data": out, "error": None}


@router.get("/held-rows/direction-mappings", dependencies=[Depends(require_member)])
async def list_direction_mappings(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    found = await held_direction.active_mappings(db, _org(user))
    return {"data": {"mappings": [held_direction.describe_mapping(m) for m in found]}, "error": None}


@router.delete("/held-rows/direction-mappings/{mapping_id}", dependencies=[Depends(require_decider_or_smmm)])
async def revoke_direction_mapping(
    mapping_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    try:
        await held_direction.revoke_mapping(db, _org(user), user.id, mapping_id)
    except held_rows.UnknownRows as exc:
        raise _not_found() from exc
    return {"data": {"revoked": mapping_id}, "error": None}


@router.get("/org/base-currency", dependencies=[Depends(require_member)])
async def get_base_currency(
    to: str | None = None, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    org = await db.get(Organization, _org(user))
    confirmed = org is not None and org.base_currency_confirmed_at is not None
    waiting = len(await held_rows.pending_rows(db, _org(user), reason=held_rows.CURRENCY_REASON))
    extra: dict[str, Any] = {}
    if to is not None and is_currency_code(to.strip().upper()):
        # Asked only by the screen that is about to change the currency: what the change would do to the ledger.
        was, left_out = await rows_left_out_by_change(db, _org(user), to)
        extra["change"] = {"from": was, "to": to.strip().upper(), "rows_left_out": left_out, "needs_confirmation": left_out > 0,
                           # False: `from` is only the currency the ledger happens to hold, nobody chose it.
                           "from_confirmed": confirmed}
    return {
        "data": {
            **extra,
            # The stored value is only the column default until someone confirms it.
            "currency": org.base_currency if org is not None and confirmed else None,
            "confirmed": confirmed,
            "waiting_for_currency": waiting,
        },
        "error": None,
    }


@router.post("/org/base-currency", dependencies=[Depends(require_decider)])
async def confirm_base_currency(
    body: CurrencyConfirmation, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    """The one way to set the company currency: owner or admin, a recorded decision with before and after
    (`services.base_currency.confirm_base_currency`, which the demo seed calls too)."""
    org = await db.get(Organization, _org(user))
    if org is None:
        raise _not_found()
    try:
        data = await base_currency.confirm_base_currency(
            db, org, user_id=user.id, currency=body.currency, acknowledge_change=body.acknowledge_change,
        )
    except base_currency.InvalidCurrency as exc:
        raise HTTPException(status_code=422, detail="Para birimi geçerli üç harfli bir kod olmalıdır.") from exc
    except base_currency.ChangeNeedsAcknowledgement as exc:
        chosen = org.base_currency_confirmed_at is not None
        # With no company currency chosen yet, `was` is only what the ledger happens to hold: never "X yerine Y".
        lead = (
            f"Şirket para biriminiz henüz seçilmedi; defterde yalnızca {exc.was} kayıt olduğu için toplamlar {exc.was} gösteriliyor. "
            f"{exc.code} seçerseniz defterdeki {exc.rows_left_out} kayıt {exc.code} toplamlarının dışında kalır."
            if not chosen else
            f"Şirket para birimini {exc.was} yerine {exc.code} yaparsanız defterdeki {exc.rows_left_out} kayıt {exc.code} toplamlarının dışında kalır."
        )
        raise HTTPException(status_code=409, detail={
            "message": (
                f"{lead} Bu kayıtlar çevrilmez ve etiketleri değişmez; kendi para biriminde ayrı gösterilir. "
                "Değişikliği bilerek yapıyorsanız onaylayın."
            ),
            "error_code": "base_currency_change_needs_confirmation",
            "from": exc.was, "to": exc.code, "rows_left_out": exc.rows_left_out, "from_confirmed": chosen,
        }) from exc
    return {"data": data, "error": None}
