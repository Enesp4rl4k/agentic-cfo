"""
WebSocket Streaming API
=======================

Token-level LLM streaming over WebSocket with optional dual-RAG grounding.
"""
from __future__ import annotations

import dataclasses
import json
import logging
from collections.abc import AsyncIterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from pydantic import BaseModel
from starlette.websockets import WebSocketState

from app.api import ws_auth
from app.api.access import can_access
from app.api.auth import get_current_user
from app.core.client_ip import client_ip
from app.core.log_safe import exc_summary
from app.core.tenancy import set_current_tenant
from app.models.user import User
from app.platform.llm_egress import DataMode, effective_mode
from app.services import ws_ticket
from app.services.auth import decode_token
from app.services.ws_ticket import WsGrant

logger = logging.getLogger(__name__)
router = APIRouter()


async def _stream_llm_tokens(
    prompt: str,
    system_prompt: str,
    settings: Any,
    task_type: str = "quick_analysis",
) -> AsyncIterator[str]:
    try:
        from app.platform.model_gateway import stream as _gw_stream

        async for piece in _gw_stream(
            task=task_type, system_prompt=system_prompt, prompt=prompt,
        ):
            if piece:
                yield piece

    except Exception as exc:
        logger.error("LLM streaming failed: %s", exc)
        raise


def _error_text(exc: Exception) -> str:
    """The error line a chat client shows. A token budget stop is plain Turkish and says why the AI step did not run."""
    from app.platform.llm_budget import skip_note_tr
    from app.platform.model_gateway import LLMBudgetExceeded

    if isinstance(exc, LLMBudgetExceeded):
        return skip_note_tr(exc.reason)
    return "Yanıt şu an üretilemedi; biraz sonra yeniden deneyin. Sayısal analizleriniz etkilenmedi."


async def _owns_job(job_id: str, user: Any) -> bool:
    from app.database import session_factory
    from app.models.analysis_job import AnalysisJob

    try:
        async with session_factory()() as db:
            job = await db.get(AnalysisJob, job_id)
    except Exception as exc:
        logger.warning("Chat job ownership check failed: %s", exc)
        return False
    return job is not None and can_access(user, org_id=job.org_id, user_id=job.user_id)


async def _build_chat_prompt(
    question: str,
    job_id: str | None,
    org_id: str | None,
    user: Any,
) -> tuple[str, str, Any | None]:
    """Returns (system_prompt, user_prompt, GroundedChatPack|None).

    `org_id` is the caller's own organisation, never one the client named; a
    `job_id` that is not the caller's is treated as absent.
    """
    # A job the caller does not own is treated as absent, before anything
    # reads it. (A block here used to put the job's P&L into the prompt from
    # `job.result`; AnalysisJob has no such attribute, so it raised, was
    # swallowed, and never added a figure. Grounding below is the real path.)
    if job_id and not await _owns_job(job_id, user):
        job_id = None

    context_block = "Genel finansal analiz modu."

    base_system = (
        "Sen bir C-Suite düzeyinde Türk iş danışmanı ve CFO asistanısın. "
        "Şirket verilerini kullanarak kısa, net ve eyleme dönüştürülebilir cevaplar ver. "
        "Sayısal verileri vurgula. Türkçe yanıtla.\n\n"
        f"Mevcut Şirket Verisi:\n{context_block}"
    )

    if org_id:
        try:
            from app.database import session_factory
            from app.services.chat_grounding import prepare_grounded_chat

            async with session_factory()() as db:
                pack = await prepare_grounded_chat(
                    db=db,
                    org_id=org_id,
                    question=question,
                    base_system_prompt=base_system,
                    job_id=job_id,
                    locale="tr",
                )
                return pack.system_prompt, question, pack
        except Exception as exc:
            logger.warning("Grounded WS prompt failed, using base context: %s", exc)

    return base_system, question, None


_bearer = HTTPBearer(auto_error=False)

SESSION_ENDED_TEXT = "Oturum bu şirket için artık geçerli değil."


async def _live_user(grant: WsGrant, own_org_id: str | None, ip: str | None) -> User | None:
    """The user the open socket still stands for, or None: removed, deactivated, switched away, IP-listed out, expired."""
    user = await ws_auth.websocket_caller(grant, ip)
    if user is None or (user.org_id and str(user.org_id) != own_org_id) or (
        own_org_id is not None and not await ws_auth.still_acting_in(str(user.id), own_org_id)
    ) or (own_org_id is None and user.org_id):
        return None
    return user


async def _end_session(websocket: WebSocket, grant: WsGrant, own_org_id: str | None, ip: str | None) -> None:
    """Say the session behind the socket is over, and close it (1008).

    Only a session that merely ran out of time says so, in the machine-readable `code` and the close reason: it is
    the one case in which the page may reconnect and send the question again. Everything else (company switch,
    removal, deactivation, token version, IP list) keeps the generic frame, so no client resends it anywhere.
    """
    ran_out = ws_auth.expired(grant.expires_at) and await _live_user(
        dataclasses.replace(grant, expires_at=int(ws_auth.now_epoch()) + 60), own_org_id, ip
    ) is not None
    frame: dict[str, Any] = {"type": "error", "message": SESSION_ENDED_TEXT}
    if ran_out:
        frame["code"] = ws_auth.SESSION_EXPIRED
    await _send(websocket, frame)
    await websocket.close(code=ws_auth.REFUSED, reason=ws_auth.SESSION_EXPIRED if ran_out else None)


class WsTicketRequest(BaseModel):
    channel: Literal["alerts", "chat"]


@router.post("/ws/ticket")
async def create_ws_ticket(
    body: WsTicketRequest,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    """A one-time ticket to open a WebSocket, so the session token never goes in a URL.

    Asked for over the normal Authorization header, right before connecting (and
    again on every reconnect). It is good for a few seconds, once, for this user,
    this company and this channel only. Any member may ask, a viewer included: the
    sockets are read feeds and the socket re-checks membership as it always did.
    """
    # Session (JWT) callers only: an API key could never open a socket and still cannot. `get_current_user` tries
    # the bearer token first and only falls back to X-API-Key without one, so a bearer token here is the one it
    # validated; its `exp` bounds the socket.
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Canlı bağlantı için oturum açmanız gerekir (API anahtarı yetmez).")
    try:
        exp = int(decode_token(credentials.credentials).get("exp") or 0)
    except InvalidTokenError:  # it expired between `get_current_user` and here
        raise HTTPException(status_code=401, detail="Oturum süresi doldu.") from None
    org_id = str(current_user.org_id) if current_user.org_id else None
    try:
        ticket = await ws_ticket.issue(
            str(current_user.id), org_id, int(current_user.token_version or 0), f"ws:{body.channel}", exp
        )
    except ws_ticket.TicketRefused:
        raise HTTPException(status_code=403, detail="Bu şirket için canlı bağlantı açılamaz.") from None
    # `org_id`: the company the ticket (and so the socket) is bound to; the page checks it is the one it is showing.
    return {"data": {"ticket": ticket, "expires_in": ws_ticket.TTL_SECONDS, "org_id": org_id}, "error": None}


@router.websocket("/ws/chat")
async def websocket_chat(
    websocket: WebSocket,
    ticket: str | None = Query(None),
) -> None:
    # The socket used to take no token and to ground its answer in whatever
    # job and organisation the client named: another company's figures, on
    # our model bill. Signed-in callers only, and only their own data.
    user = await ws_auth.websocket_caller(ticket, client_ip(websocket), purpose="ws:chat")
    if user is None:
        await websocket.close(code=ws_auth.REFUSED)
        return
    own_org_id = str(user.org_id) if user.org_id else None
    # The ticket is spent; what stays is who it stood for, to ask again before every message.
    grant = WsGrant(str(user.id), own_org_id, int(user.token_version or 0), int(getattr(user, "ws_expires_at", 0)))
    await websocket.accept()
    logger.info("WebSocket chat connection opened")

    try:
        from app.config import get_settings
        from app.services.llm_structured import _is_placeholder_key

        settings = get_settings()

        while True:
            try:
                raw = await websocket.receive_text()
            except WebSocketDisconnect:
                break

            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await _send(websocket, {"type": "error", "message": "Geçersiz JSON"})
                continue

            msg_type = msg.get("type", "chat")

            if msg_type == "ping":
                if ws_auth.expired(grant.expires_at):  # a socket that only pings does not outlive its session either
                    await _end_session(websocket, grant, own_org_id, client_ip(websocket))
                    return
                await _send(websocket, {"type": "pong"})
                continue

            # The ticket was spent once, at connect. Everything after it is asked again, per message:
            # a removed, deactivated or switched-away person is refused and the socket closed, so the
            # answer is never grounded in a company they no longer act in.
            user = await _live_user(grant, own_org_id, client_ip(websocket))
            if user is None:
                await _end_session(websocket, grant, own_org_id, client_ip(websocket))
                return

            set_current_tenant(own_org_id)
            if msg_type == "chat":
                question = msg.get("question", "").strip()
                job_id = msg.get("job_id") or None

                if not question:
                    await _send(websocket, {"type": "error", "message": "Soru boş olamaz"})
                    continue

                ai_off = (await effective_mode(own_org_id)).mode == DataMode.OFF
                if ai_off or _is_placeholder_key(settings.openai_api_key):
                    mock = (
                        "Yapay zekâya veri gönderimi bu şirket için kapalı (LLM_DATA_MODE=off); sorunuz yanıtlanmadı."
                        if ai_off else
                        "Yapay zekâ yanıtı bu ortamda yapılandırılmamış (OpenAI API anahtarı yok); "
                        "sorunuz yanıtlanmadı."
                    )
                    await _send(websocket, {"type": "token", "content": mock})
                    await _send(
                        websocket,
                        {
                            "type": "done",
                            "full_text": mock,
                            "evidence_found": False,
                        },
                    )
                    continue

                await _send(websocket, {"type": "status", "message": "Analiz ediliyor…"})

                try:
                    system_prompt, user_prompt, grounded_pack = await _build_chat_prompt(
                        question, job_id, own_org_id, user
                    )
                except Exception as exc:
                    logger.warning("Context build failed: %s", exc)
                    system_prompt = (
                        "Sen bir C-Suite düzeyinde Türk iş danışmanısın. "
                        "Kısa ve net cevaplar ver. Türkçe yanıtla."
                    )
                    user_prompt = question
                    grounded_pack = None

                full_text = ""
                evidence_meta: dict[str, Any] = {
                    "evidence_found": False,
                    "evidence_tx_count": 0,
                    "evidence_semantic_count": 0,
                    "evidence_retriever_version": "none",
                    "grounding_validated": True,
                }
                try:
                    async for token in _stream_llm_tokens(
                        prompt=user_prompt,
                        system_prompt=system_prompt,
                        settings=settings,
                        task_type="quick_analysis",
                    ):
                        full_text += token
                        await _send(websocket, {"type": "token", "content": token})

                    if grounded_pack is not None:
                        from app.services.chat_grounding import finalize_grounded_answer

                        full_text, validated = finalize_grounded_answer(
                            full_text, grounded_pack, locale="tr"
                        )
                        evidence_meta = grounded_pack.to_meta()
                        evidence_meta["grounding_validated"] = validated

                    await _send(
                        websocket,
                        {
                            "type": "done",
                            "full_text": full_text,
                            **evidence_meta,
                        },
                    )

                except Exception as exc:
                    logger.error("Streaming error org=%s: %s", own_org_id, exc_summary(exc))
                    await _send(websocket, {"type": "error", "message": _error_text(exc)})

            else:
                await _send(
                    websocket,
                    {"type": "error", "message": f"Bilinmeyen mesaj tipi: {msg_type}"},
                )

    except WebSocketDisconnect:
        logger.info("WebSocket chat disconnected")
    except Exception as exc:
        logger.error("WebSocket error: %s", exc)
        if websocket.client_state == WebSocketState.CONNECTED:
            try:
                await _send(websocket, {"type": "error", "message": "Sunucu hatası"})
            except Exception:
                pass
    finally:
        logger.info("WebSocket chat connection closed")


async def _send(ws: WebSocket, data: dict) -> None:
    try:
        if ws.client_state == WebSocketState.CONNECTED:
            await ws.send_text(json.dumps(data, ensure_ascii=False))
    except Exception:
        pass
