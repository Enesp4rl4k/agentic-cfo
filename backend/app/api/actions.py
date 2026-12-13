"""
Actions & Execution API

CEO Onay Paneli (Human-in-the-Loop) ve Otonom Eylemleri yöneten API.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import current_user_org_matches, require_decider
from app.api.auth import get_current_user
from app.database import get_db
from app.models.decision import DecidedVia, DecisionKind
from app.models.user import User
from app.services.decisions import record_decision
from app.services.execution.action_runner import NOT_CONNECTED, NOT_FOUND, get_action_runner
from app.services.negotiation.boardroom_memory import get_boardroom_memory

router = APIRouter(tags=["actions"])
logger = logging.getLogger(__name__)


class ActionApproveRequest(BaseModel):
    custom_params: dict[str, Any] | None = None


class ActionRejectRequest(BaseModel):
    # The person's own words, or nothing: a rejection with no reason is stored as having none, never as a
    # sentence the person did not write.
    reason: str | None = Field(default=None, max_length=1000)


def _actor_of(user: User) -> str:
    """Who decided, as the record names them: the e-mail, else the person's own name, else their id.

    Never a role: a guess such as "CEO" would read as the identity of whoever clicked."""
    return (user.email or "").strip() or (user.full_name or "").strip() or str(user.id)


@router.get("/actions/pending")
async def get_pending_actions(
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """CEO onayını bekleyen aksiyon maddelerini listeler."""
    memory = get_boardroom_memory()
    pending = memory.list_pending_actions(str(user.org_id) if user.org_id else None)
    return {
        "status": "success",
        "count": len(pending),
        "actions": [
            {
                "id": a.id,
                "debate_id": a.debate_id,
                "description": a.description,
                "responsible_agent": a.responsible_agent,
                "status": a.status,
                "created_at": a.created_at,
            }
            for a in pending
        ],
    }


@router.post("/actions/{action_id}/approve",
    dependencies=[Depends(require_decider)])
async def approve_action(
    action_id: str,
    body: ActionApproveRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Onay isteği. Hiçbir aksiyon türünün bağlayıcısı yok: 501 `action_not_connected`, hiçbir şey yapılmaz."""
    # An approved action is sent to an external system (ERP, ads). Actions had
    # no organisation, so any user could execute any company's.
    action = get_boardroom_memory().get_action_by_id(action_id)
    if action is None or not current_user_org_matches(user, action.org_id):
        raise HTTPException(status_code=404, detail="Aksiyon bulunamadı.")
    runner = get_action_runner()
    params = body.custom_params if body else None
    result = await runner.execute_action(
        action_id=action_id,
        approved_by_user_id=_actor_of(user),
        custom_params=params,
    )

    # The person's yes is recorded whatever came of it: an approval that ran nothing (not connected)
    # says so in its outcome, so the log never reads as if something had been done.
    if (result.success or result.outcome == NOT_CONNECTED) and user.org_id:
        await record_decision(
            db, org_id=str(user.org_id), kind=DecisionKind.ACTION_DECISION, target_type="boardroom_action",
            target_id=action_id,
            outcome="approved" if result.success else "approved_not_executed",
            decided_via=DecidedVia.HUMAN, decided_by=str(user.id),
            evidence_refs=[{"type": "boardroom_debate", "id": action.debate_id}] if action.debate_id else None,
            after={"executed": bool(result.success), "result": result.outcome, "action_kind": result.action_kind},
        )
        await db.commit()

    if result.outcome == NOT_CONNECTED:
        # Honest outcome: nothing was called, nothing was recorded as done. 501 so
        # the screen can say "not connected" instead of showing a success.
        return JSONResponse(
            status_code=501,
            content={
                "detail": result.message,
                "error_code": "action_not_connected",
                "executed": False,
                "action_id": action_id,
                "action_kind": result.action_kind,
            },
        )
    if not result.success:
        status = 404 if result.outcome == NOT_FOUND else 409
        raise HTTPException(status_code=status, detail=result.message)

    return {
        "status": "executed",
        "action_id": action_id,
        "result": {
            "message": result.message,
            "action_kind": result.action_kind,
            "payload": result.payload,
            "timestamp": result.timestamp,
        },
    }


@router.post("/actions/{action_id}/reject",
    dependencies=[Depends(require_decider)])
async def reject_action(
    action_id: str,
    body: ActionRejectRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """CEO'nun aksiyonu reddetmesi."""
    # An approved action is sent to an external system (ERP, ads). Actions had
    # no organisation, so any user could execute any company's.
    action = get_boardroom_memory().get_action_by_id(action_id)
    if action is None or not current_user_org_matches(user, action.org_id):
        raise HTTPException(status_code=404, detail="Aksiyon bulunamadı.")
    reason = (body.reason or "").strip() or None
    runner = get_action_runner()
    success = await runner.reject_action(
        action_id=action_id,
        rejected_by_user_id=_actor_of(user),
        reason=reason,
    )
    if not success:
        raise HTTPException(status_code=404, detail="Aksiyon bulunamadı.")
    if user.org_id:
        await record_decision(
            db, org_id=str(user.org_id), kind=DecisionKind.ACTION_DECISION, target_type="boardroom_action",
            target_id=action_id, outcome="rejected", decided_via=DecidedVia.HUMAN, decided_by=str(user.id),
            reason=reason,
            evidence_refs=[{"type": "boardroom_debate", "id": action.debate_id}] if action.debate_id else None,
        )
        await db.commit()
    return {"status": "rejected", "action_id": action_id, "reason": reason}
