"""
Muhasebe API — MUHASEBE-5

Endpoint'ler:
  POST /muhasebe/analiz        — İşlemleri THP + double-entry ile analiz et
  GET  /muhasebe/onay-kuyrugu  — SMMM onay bekleyen kayıtları listele
  POST /muhasebe/onayla/{id}   — Kaydı onayla
  POST /muhasebe/duzelt/{id}   — Kaydı düzelt (hesap kodu değiştir)
  POST /muhasebe/reddet/{id}   — Kaydı reddet
  GET  /muhasebe/mizan/{job_id}— Job için mizan özeti
"""
from __future__ import annotations

import asyncio
import logging
import os
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import require_writer
from app.api.auth import get_current_user
from app.api.deps_regional import require_tr_pack
from app.config import get_settings
from app.database import get_db
from app.models.analysis_job import AnalysisJob
from app.models.organization import Organization

if TYPE_CHECKING:
    # Imported for annotations only: the service is loaded lazily inside the
    # handlers, like every other service in this module.
    from app.services.edefter_xbrl import EDefterXBRL, LedgerOwner
from app.api.access import load_owned_job, owned_job
from app.core.http_headers import content_disposition
from app.models.report import Report, ReportFormat
from app.models.transaction import Transaction
from app.models.user import User

router = APIRouter()
logger = logging.getLogger(__name__)

_MUHASEBE_JOURNAL_REPORT = "tr_muhasebe_journal"

# The persistence helpers live in the service, so `POST /runs/{id}/resume` can
# save a re-driven run the same way. Old names kept for the callers below.
from app.services.accounting.journal_store import (
    enqueue_review as _enqueue_smmm_review,
)
from app.services.accounting.journal_store import (
    persist_journal as _persist_muhasebe_journal,
)
from app.services.accounting.journal_store import (
    persist_tr_vertical_result,
)
from app.services.accounting.org_context import (
    guven_gecmisi as _guven_gecmisi,
)
from app.services.accounting.org_context import (
    kurum_kurallari as _kurum_kurallari,
)
from app.services.accounting.org_context import yukle as org_context_yukle

# ── Pydantic şemaları ─────────────────────────────────────────────────────────

class MuhasebeAnalizRequest(BaseModel):
    job_id: str
    company_name: str | None = None
    donem: str | None = Field(None, description="Dönem (ör. '2024-01')")
    use_llm_fallback: bool = True


class TRVerticalRequest(BaseModel):
    job_id: str
    company_name: str | None = None
    donem: str | None = Field(None, description="Dönem (ör. '2024-01')")


class OnayRequest(BaseModel):
    onay_notu: str | None = None


class DuzeltiRequest(BaseModel):
    yeni_hesap_kodu: str = Field(..., description="THP hesap kodu (ör. '770')")
    yeni_hesap_adi: str
    duzeltme_aciklama: str | None = None


class ReddetRequest(BaseModel):
    red_neden: str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/muhasebe/analiz",
    dependencies=[Depends(require_writer)], status_code=status.HTTP_201_CREATED)
async def muhasebe_analiz(
    body: MuhasebeAnalizRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Bir analiz job'unun işlemlerini THP sınıflandır ve yevmiye kaydı oluştur.
    SMMM onayı gereken kayıtları otomatik olarak onay kuyruğuna ekle.
    """
    from app.agents.accounting.orchestrator import get_muhasebe_agent

    # Job kontrolü
    # `owner`/`admin` are roles inside one organisation; this used to let
    # them into every other organisation's jobs.
    job = await load_owned_job(db, body.job_id, current_user)

    # İşlemleri yükle
    tx_result = await db.execute(
        select(Transaction).where(Transaction.job_id == body.job_id)
    )
    txs = tx_result.scalars().all()

    if not txs:
        raise HTTPException(
            status_code=400,
            detail="Bu analize ait işlem bulunamadı. Önce analizi çalıştırın.",
        )

    # A journal is kept per currency: one run per currency, never one trial balance adding USD to TRY.
    # Rows in another currency are NOT dropped from what the accountant sees: their entries are tagged
    # `para_birimi` and listed with their own totals; only the statutory outputs (mizan, e-Defter) are
    # restricted to the primary currency, with the left-out count said (`approved_journal.yukle`).
    from app.agents.accounting.currency_merge import merge_runs
    from app.services.accounting.currency_runs import groups_by_currency
    from app.services.ledger import base_currency_of

    journal_currency = await base_currency_of(db, str(job.org_id)) if job.org_id else "TRY"
    tx_dicts = [
        {
            "id":               tx.id,
            "amount_kurus":     tx.amount_kurus,
            "type":             tx.type,
            "description":      tx.description,
            "vendor":           tx.vendor,
            "transaction_date": tx.transaction_date.isoformat() if tx.transaction_date else None,
            # The column is not nullable, so a row whose date could not be read
            # already holds a placeholder. Without this flag the engine sees a
            # perfectly ordinary date and books it into the wrong period.
            "date_is_estimated": bool(tx.date_is_estimated),
            # The document did not state the currency: the organisation's confirmed one was assumed.
            "currency_assumed": bool(tx.currency_assumed),
            # What the source document stated, so the journal can split it
            # instead of telling the reviewer the source said nothing.
            "kdv_kurus": tx.kdv_kurus,
            "stopaj_kurus": tx.stopaj_kurus,
            # The source's own account: copied into the journal, not re-guessed.
            "account_code": tx.account_code,
        }
        for tx in txs
    ]
    # The currency is stated on every row, and a blank one is said to be unknown ("?"), not counted as the
    # journal's currency: `groups_by_currency` no longer assumes the primary for a row that names none.
    currency_of_tx = {tx.id: (tx.currency or "").strip().upper() or "?" for tx in txs}

    # Muhasebe analizi — CoA adapter follows org regional packs
    packs: list[str] = []
    if job.org_id:
        from app.models.organization import Organization
        from app.services.regional.packs import normalize_packs

        org = await db.get(Organization, str(job.org_id))
        if org:
            packs = normalize_packs(getattr(org, "regional_packs", None))

    from app.platform.authority_matrix import load_active_rules

    authority_rules = await load_active_rules(
        str(job.org_id) if job.org_id else None, db
    )

    # İlişkili taraf sicili: eşleşen işlemler `is_related_party` ile
    # işaretlenir. Yetki matrisinin ilişkili-taraf kuralı bu bayrağı okur ama
    # bugüne kadar onu kimse doldurmuyordu, yani kural hiç ateşlenmedi.
    related_flagged = 0
    if job.org_id:
        from app.services.related_party import annotate_transactions, load_active_parties

        parties = await load_active_parties(str(job.org_id), db)
        related_flagged = annotate_transactions(tx_dicts, parties)
        if related_flagged:
            logger.info(
                "İlişkili taraf: %d işlem işaretlendi (job=%s)", related_flagged, body.job_id
            )

    agent = get_muhasebe_agent(
        use_llm_fallback=body.use_llm_fallback,
        regional_packs=packs,
    )
    guven = await _guven_gecmisi(db, str(job.org_id) if job.org_id else None)
    kurum = await _kurum_kurallari(db, str(job.org_id) if job.org_id else None)
    for d in tx_dicts:
        d["currency"] = currency_of_tx[d["id"]]
    runs = {}
    for cur, group in groups_by_currency(tx_dicts, journal_currency).items():
        runs[cur] = await agent.run(
            job_id=body.job_id,
            transactions=group,
            company_name=body.company_name,
            donem=body.donem,
            authority_rules=authority_rules,
            guven_gecmisi=guven,
            kurum_kurallari=kurum,
        )
    sonuc = merge_runs(runs, journal_currency)

    # SMMM onay kuyruğu — Turkey pack only
    onay_eklendi = await _enqueue_smmm_review(
        db,
        job_id=body.job_id,
        org_id=str(job.org_id) if job.org_id else None,
        user_id=current_user.id,
        items=sonuc.onay_kuyrugu,
        packs=packs,
    )

    # Persist the full journal (incl. auto-posted entries) so the defensibility
    # packet can itemise every decision later. Upsert the latest per job.
    await _persist_muhasebe_journal(db, body.job_id, sonuc.to_full_dict())

    await db.commit()

    result_dict = sonuc.to_dict()
    result_dict["onay_kuyruguna_eklendi"] = onay_eklendi
    result_dict["iliskili_taraf_isaretlendi"] = related_flagged
    result_dict["coa_adapter"] = "tr_thp" if "tr" in packs else "generic_gaap"

    logger.info(
        "Muhasebe analizi tamamlandı: job=%s kayıt=%d onay=%d",
        body.job_id, sonuc.kayit_sayisi, onay_eklendi,
    )

    return {"data": result_dict, "error": None}


@router.post("/muhasebe/tr-vertical",
    dependencies=[Depends(require_writer)], status_code=status.HTTP_201_CREATED)
async def muhasebe_tr_vertical(
    body: TRVerticalRequest,
    current_user: User = Depends(require_tr_pack),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    L3 autopilot for the TR accounting vertical: runs the uploaded file through
    the CFO pipeline → TR accounting → board deck in one unattended pass and
    returns a single consolidated approval gate. Never auto-approves.
    """
    from app.agents.tr_vertical import run_tr_vertical

    # `owner`/`admin` are roles inside one organisation; this used to let
    # them into every other organisation's jobs.
    job = await load_owned_job(db, body.job_id, current_user)
    if not job.file_path:
        raise HTTPException(status_code=400, detail="Analize ait dosya yolu yok.")

    from app.agents.run_ledger import agent_run
    from app.platform.authority_matrix import load_active_rules

    authority_rules = await load_active_rules(
        str(job.org_id) if job.org_id else None, db
    )

    async with agent_run(
        db,
        pipeline="tr_vertical",
        org_id=str(job.org_id) if job.org_id else None,
        job_id=body.job_id,
    ) as _run:
        result = await run_tr_vertical(
            job_id=body.job_id,
            file_path=job.file_path,
            file_type=job.file_type,
            org_id=str(job.org_id) if job.org_id else None,
            period=body.donem,
            company_name=body.company_name,
            authority_rules=authority_rules,
            **await org_context_yukle(db, str(job.org_id) if job.org_id else None),
        )
        _run.node(result.stage)
        if any(e for e in result.errors):
            _run.row.error = "; ".join(result.errors)[:2000]
        if result.stage != "done":
            _run.row.status = "halted"
        elif result.approval_required:
            _run.row.status = "awaiting_review"
        _run.row.result_ref = {
            "stage": result.stage,
            "approval_required": result.approval_required,
            "board_deck_pdf_size": result.to_dict().get("board_deck_pdf_size"),
            "reconciliation": result.reconciliation,
            "confidence_breakdown": (result.cfo or {}).get("confidence_breakdown"),
            "min_confidence": (result.cfo or {}).get("min_confidence"),
        }

    # Persist the journal and queue what policy reserved for a human.
    await persist_tr_vertical_result(
        db,
        job_id=body.job_id,
        org_id=str(job.org_id) if job.org_id else None,
        user_id=current_user.id,
        result=result,
    )

    # Record the generated board deck so it can be fetched later (GET below).
    if result.board_deck_pdf_path:
        existing = (
            await db.execute(
                select(Report)
                .where(
                    Report.job_id == body.job_id,
                    Report.report_type == "tr_board_deck",
                    Report.report_format == ReportFormat.PDF,
                )
                .order_by(desc(Report.created_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing:
            existing.file_path = result.board_deck_pdf_path
        else:
            db.add(
                Report(
                    job_id=body.job_id,
                    report_type="tr_board_deck",
                    report_format=ReportFormat.PDF,
                    file_path=result.board_deck_pdf_path,
                )
            )
        await db.commit()

    logger.info(
        "TR vertical (API): job=%s stage=%s approval_required=%s",
        body.job_id, result.stage, result.approval_required,
    )
    return {
        "data": result.to_dict(),
        "error": ("; ".join(result.errors) or None) if result.errors else None,
        "meta": {"depth_level": 3, "auto_approved": False},
    }


@router.get("/muhasebe/tr-vertical/{job_id}/board-deck.pdf")
async def muhasebe_tr_vertical_board_deck(
    job_id: str,
    current_user: User = Depends(require_tr_pack),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Download the board-deck PDF produced by the last TR-vertical run for this job."""
    # `owner`/`admin` are roles inside one organisation; this used to let
    # them into every other organisation's jobs.
    await load_owned_job(db, job_id, current_user)

    report = (
        await db.execute(
            select(Report)
            .where(
                Report.job_id == job_id,
                Report.report_type == "tr_board_deck",
                Report.report_format == ReportFormat.PDF,
            )
            .order_by(desc(Report.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    if not report or not report.file_path or not os.path.exists(report.file_path):
        raise HTTPException(status_code=404, detail="Yönetim kurulu sunumu bulunamadı.")

    return FileResponse(
        path=report.file_path,
        media_type="application/pdf",
        filename=f"yonetim-kurulu-{job_id}.pdf",
    )


@router.get("/muhasebe/{job_id}/yevmiye-dokumu.xml")
async def muhasebe_yevmiye_dokumu(
    job_id: str,
    current_user: User = Depends(require_tr_pack),
    db: AsyncSession = Depends(get_db),
    donem: str | None = None,
) -> Response:
    """Aylık yevmiye dökümü — savunulabilirlik paketiyle aynı kayıtlardan.

    **Bu bir e-Defter değildir ve GİB'e beyan edilemez.** GİB'in e-Defteri
    XBRL GL'dir ve `edefter.xsd` ile doğrulanır; bu döküm o şemadan kök
    elemanda reddedilir. Beyan edilebilir defter için
    `GET /muhasebe/{job_id}/e-defter.xml` kullanın.

    Kaynak, `tr_muhasebe_journal` raporudur: SMMM'nin onayladığı ve paketin
    mühürlediği satırların ta kendisi.
    """
    from app.services.accounting.approved_journal import yukle as onayli_yukle
    from app.services.gib_edefter import EDefterGenerator
    from app.services.smmm_defensibility import DefensibilityError

    # `owner`/`admin` are roles inside one organisation; this used to let
    # them into every other organisation's jobs.
    await load_owned_job(db, job_id, current_user)

    from app.services.org_identity import vkn_of

    vkn = await vkn_of(db, str(current_user.org_id) if current_user.org_id else None)
    if not vkn:
        raise HTTPException(
            status_code=503,
            detail="Şirketinizin vergi kimlik numarası (VKN) tanımlı değil; döküm üretilemez. "
            "Şirket ayarlarından VKN'yi girin.",
        )

    try:
        _journal, onayli = await onayli_yukle(db, job_id)
    except DefensibilityError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    org = await db.get(Organization, str(current_user.org_id)) if current_user.org_id else None
    from app.services.edefter_xbrl import EDefterError, ledger_period

    try:
        period, chosen = ledger_period(list(onayli.entries), donem)
    except EDefterError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    package = EDefterGenerator.generate_journal_xml(
        entries=[dict(e) for e in chosen],
        period=period,
        vkn=vkn,
        company_title=((org.legal_title or org.name) if org else "Şirket"),
    )
    if not package.is_balanced:
        # An unbalanced defter is not something to hand to the tax authority.
        raise HTTPException(
            status_code=409,
            detail=(
                f"Yevmiye dengeli değil (borç {package.total_debit_cents} / "
                f"alacak {package.total_credit_cents}) — döküm üretilmedi."
            ),
        )

    return Response(
        content=package.journal_xml,
        media_type="application/xml",
        headers={
            "Content-Disposition": content_disposition(f"yevmiye-dokumu-{period}-{job_id}.xml"),
            "X-Yevmiye-SHA256": package.sha256_hash,
            "X-Yevmiye-Entry-Count": str(package.entry_count),
            # Said in the response as well as the docstring: a client that only
            # reads headers must not mistake this for a filing.
            "X-Not-A-GIB-Filing": "true",
            **_left_out_header(dict(onayli.left_out_currency)),
        },
    )



# ── e-Defter (XBRL GL) ───────────────────────────────────────────────────────
# The real thing: validated against the edefter.xsd GİB publishes, in the
# format its own samples use. Still unsigned — see the response headers.

_LEFT_OUT: ContextVar[dict[str, int] | None] = ContextVar("muhasebe_left_out_currency", default=None)


def _left_out_header(left: dict[str, int]) -> dict[str, str]:
    """`X-Para-Birimi-Disi: USD=3`: entries left out of a statutory export because they are in another
    currency than the journal's primary one. Absent when nothing was left out."""
    if not left:
        return {}
    return {"X-Para-Birimi-Disi": ", ".join(f"{c}={n}" for c, n in sorted(left.items()))}


async def _edefter_context(
    job_id: str, current_user: User, db: AsyncSession, donem: str | None = None
) -> tuple[list[dict], str, LedgerOwner]:
    """Shared preflight for both ledgers, so they cannot describe different books."""
    from app.core.branding import get_brand
    from app.services.accounting.approved_journal import yukle as onayli_yukle
    from app.services.edefter_xbrl import LedgerOwner
    from app.services.smmm_defensibility import DefensibilityError

    # `owner`/`admin` are roles inside one organisation; this used to let
    # them into every other organisation's jobs.
    await load_owned_job(db, job_id, current_user)

    from app.services.org_identity import vkn_of

    vkn = await vkn_of(db, str(current_user.org_id) if current_user.org_id else None)
    if not vkn:
        raise HTTPException(
            status_code=503,
            detail="Şirketinizin vergi kimlik numarası (VKN) tanımlı değil; e-Defter üretilemez. "
            "Şirket ayarlarından VKN'yi girin.",
        )

    try:
        _journal, onayli = await onayli_yukle(db, job_id)
    except DefensibilityError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    org = (
        await db.get(Organization, str(current_user.org_id))
        if current_user.org_id else None
    )
    from app.services.edefter_xbrl import EDefterError, ledger_period

    _LEFT_OUT.set(dict(onayli.left_out_currency))
    # The period is the month the entries are in. It used to be read from a
    # `donem` field nothing wrote, falling back to the job's creation month.
    try:
        period, entries = ledger_period(list(onayli.entries), donem)
    except EDefterError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    brand = get_brand()

    owner = LedgerOwner(
        vkn=vkn,
        title=((org.legal_title or org.name) if org else "Şirket"),
        # Address, phone and accountant details are left blank rather than
        # filled with something plausible. GİB's format for the producer is
        # VKN##üretici##yazılım##sürüm.
        software_name=f"{vkn}##{brand.name}##{brand.name} e-Defter##1.0",
    )
    return [dict(e) for e in entries], period, owner


def _edefter_response(pkg: EDefterXBRL, job_id: str) -> Response:
    if not pkg.is_balanced:
        # An unbalanced ledger is not something to hand to the tax authority.
        raise HTTPException(
            status_code=409,
            detail=(
                f"Defter dengeli değil (borç {pkg.total_debit_kurus} / "
                f"alacak {pkg.total_credit_kurus}) — e-Defter üretilmedi."
            ),
        )
    return Response(
        content=pkg.xml,
        media_type="application/xml",
        headers={
            "Content-Disposition": content_disposition(f"{pkg.file_name}"),
            "X-EDefter-SHA256": pkg.sha256_hash,
            "X-EDefter-Entry-Count": str(pkg.entry_count),
            "X-EDefter-Line-Count": str(pkg.line_count),
            "X-EDefter-KDV-Unverified": str(pkg.kdv_unverified),
            # Structurally complete, legally incomplete. Said in the response
            # so a client that only reads headers cannot miss it — as a stable
            # code, because a header is latin-1 and the reason is Turkish prose.
            # The prose lives in the OpenAPI description, where it can be read.
            "X-EDefter-Filable": "false",
            "X-EDefter-Unfilable-Code": "unsigned-no-berat",
            **_left_out_header(_LEFT_OUT.get() or {}),
        },
    )


@router.get("/muhasebe/{job_id}/e-defter.xml")
async def muhasebe_edefter_yevmiye(
    job_id: str,
    current_user: User = Depends(require_tr_pack),
    db: AsyncSession = Depends(get_db),
    donem: str | None = None,
) -> Response:
    """GİB e-Defter yevmiye defteri (XBRL GL) — `edefter.xsd`'den geçer.

    **Beyan edilebilir değildir.** Yükleyebilmek için mali mühür ya da nitelikli
    e-imza ile XAdES imzalanması ve beratının alınması gerekir; ikisi de bu
    sunucuda yok. Belge yapısal olarak tamdır, hukuken eksiktir — yanıt
    başlıkları bunu açıkça söyler.

    Kaynak, `tr_muhasebe_journal` raporudur: SMMM'nin onayladığı ve
    savunulabilirlik paketinin mühürlediği satırların ta kendisi. Beyan edilen
    defterin denetlenen kayıttan ayrışmaması bunun tek amacı.
    """
    from app.services.edefter_xbrl import EDefterError, EDefterXBRLGenerator

    entries, period, owner = await _edefter_context(job_id, current_user, db, donem)
    try:
        pkg = EDefterXBRLGenerator.generate_journal(
            entries, period=period, owner=owner
        )
    except EDefterError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _edefter_response(pkg, job_id)


@router.get("/muhasebe/{job_id}/e-defter-kebir.xml")
async def muhasebe_edefter_kebir(
    job_id: str,
    current_user: User = Depends(require_tr_pack),
    db: AsyncSession = Depends(get_db),
    donem: str | None = None,
) -> Response:
    """GİB e-Defter büyük defteri (kebir, XBRL GL).

    Kebir ikinci bir gerçek kaynağı değildir: aynı yevmiye satırlarının hesap
    kırılımında okunmuş hâlidir. GİB ikisinin tutmasını kontrol eder, ve tek
    kaynaktan türetmek tutmalarının tek yoludur.
    """
    from app.services.edefter_xbrl import EDefterError, EDefterXBRLGenerator

    entries, period, owner = await _edefter_context(job_id, current_user, db, donem)
    try:
        pkg = EDefterXBRLGenerator.generate_ledger(entries, period=period, owner=owner)
    except EDefterError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _edefter_response(pkg, job_id)


async def _edefter_build(
    job_id: str, kind: str, current_user: User, db: AsyncSession, donem: str | None = None
) -> EDefterXBRL:
    from app.services.edefter_xbrl import EDefterError, EDefterXBRLGenerator

    if kind not in ("yevmiye", "kebir"):
        raise HTTPException(status_code=422, detail="kind yevmiye ya da kebir olmalı")
    entries, period, owner = await _edefter_context(job_id, current_user, db, donem)
    build = (
        EDefterXBRLGenerator.generate_journal if kind == "yevmiye"
        else EDefterXBRLGenerator.generate_ledger
    )
    try:
        pkg = await asyncio.to_thread(build, entries, period=period, owner=owner)
    except EDefterError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not pkg.is_balanced:
        raise HTTPException(status_code=409, detail="Defter dengeli değil — berat üretilmedi.")
    return pkg


@router.get("/muhasebe/{job_id}/e-defter-berat.xml")
async def muhasebe_edefter_berat(
    job_id: str,
    kind: str = "yevmiye",
    donem: str | None = None,
    current_user: User = Depends(require_tr_pack),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """e-Defter beratı — **önizleme**, bu sunucudaki imzasız defterden.

    Every value is derived from the defter file itself: entry count, size in
    MiB, the 391/191/600/601/602 tax detail, and the value that binds the pair.
    That last one is the defter's XAdES signature value — which an unsigned
    defter does not have. So this berat carries the defter's HashValue in its
    place and is a preview of the real one: once the taxpayer signs the defter
    with their mali mühür, the berat is regenerated from the signed file
    (`build_berat` takes it as it is) and then signed itself.

    **Beyan edilemez**, ve başlıklar bunu kod olarak söyler.
    """
    from app.services.edefter_berat import BeratError, build_berat

    pkg = await _edefter_build(job_id, kind, current_user, db, donem)
    try:
        berat = build_berat(pkg.xml.encode("utf-8"), defter_file_name=pkg.file_name)
    except BeratError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return Response(
        content=berat.xml,
        media_type="application/xml",
        headers={
            "Content-Disposition": content_disposition(berat.file_name),
            "X-EDefter-Berat-Of": pkg.file_name,
            # The tax detail is summed from the defter; entries booked gross
            # leave it short by their KDV.
            "X-EDefter-KDV-Unverified": str(pkg.kdv_unverified),
            "X-EDefter-Berat-Unique-ID": berat.unique_id,
            "X-EDefter-Berat-Size-MiB": berat.size_mib,
            "X-EDefter-Entry-Count": str(berat.number_of_entries or pkg.entry_count),
            "X-EDefter-Filable": "false",
            "X-EDefter-Unfilable-Code": "berat-preview-defter-unsigned",
        },
    )


@router.get("/muhasebe/{job_id}/e-defter/durum")
async def muhasebe_edefter_durum(
    job_id: str,
    current_user: User = Depends(require_tr_pack),
    db: AsyncSession = Depends(get_db),
    donem: str | None = None,
) -> dict[str, Any]:
    """Beyana giden yolun her adımı, yapılıp yapılmadığıyla.

    A single "not filable" flag hides how far the file got. This lists the
    steps GİB's process has, in order, and marks only what actually happened
    on this server. Nothing is inferred as done because a later step would
    need it.
    """
    from app.services.edefter_berat import BeratError, build_berat

    settings = get_settings()
    steps: list[dict[str, Any]] = []
    defter_detail = ""
    berat_detail = "Defter olmadan berat olmaz."
    berat_ok = False
    try:
        pkg = await _edefter_build(job_id, "yevmiye", current_user, db, donem)
        defter_detail = f"{pkg.file_name} — {pkg.entry_count} kayıt, dengeli"
        if pkg.kdv_unverified:
            defter_detail += (
                f"; {pkg.kdv_unverified} kayıtta KDV ayrıştırılmadı — "
                "beratın vergi detayı eksik olabilir"
            )
        try:
            build_berat(pkg.xml.encode("utf-8"), defter_file_name=pkg.file_name)
            berat_ok = True
        except BeratError as exc:
            berat_detail = str(exc)
        defter_ok = True
    except HTTPException as exc:
        if exc.status_code in (403, 404):
            raise
        defter_ok = False
        defter_detail = str(exc.detail)

    steps.append({"key": "defter", "label": "Yevmiye ve kebir üretildi",
                  "done": defter_ok, "detail": defter_detail})
    steps.append({"key": "defter_imzasi", "label": "Defter mali mühürle imzalandı",
                  "done": False,
                  "detail": "Bu sunucuda imzalayıcı yok — mükellefin mali mührü gerekir."})
    steps.append({"key": "berat", "label": "Berat üretildi",
                  "done": False,
                  "preview": berat_ok,
                  "detail": (
                      "Önizleme hazır; imzalı defterden yeniden üretilecek."
                      if berat_ok else (locals().get("berat_detail") or "Defter olmadan berat olmaz.")
                  )})
    steps.append({"key": "berat_imzasi", "label": "Berat mali mühürle imzalandı",
                  "done": False, "detail": "Defter imzasından sonra gelir."})
    steps.append({"key": "paket", "label": "Yükleme paketi (VKN-YYYYAA-YB-000000.zip)",
                  "done": False, "detail": "İki imza olmadan paket kurulmaz."})
    steps.append({"key": "gonderim", "label": "GİB'e gönderildi",
                  "done": False,
                  "detail": (
                      f"Web servis istemcisi hazır (ortam: {settings.gib_edefter_env}); "
                      "WS-Security imzalayıcısı yok, gönderim yapılmaz."
                  )})
    next_step = next((s for s in steps if not s["done"]), None)
    return {
        "data": {
            "job_id": job_id,
            "filable": False,
            "steps": steps,
            "next_step": next_step["key"] if next_step else None,
        },
        "error": None,
    }


# Onay kuyrugu (liste / onayla / duzelt / reddet) yalnizca `/smmm/onay/*` altinda.
# Buradaki kopyalar "bekliyor mu?" kontrolu olmadan karari ezebiliyordu ve hicbir
# ekran cagirmiyordu.


@router.get("/muhasebe/{job_id}/uzlastirma")
async def pnl_uzlastirma(
    job_id: str,
    job: AnalysisJob = Depends(owned_job),
    current_user: User = Depends(require_tr_pack),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """CFO K/Z'si ile onaylı yevmiye aynı işlemleri ne kadar tutarlı gösteriyor.

    Kalem kalem bir ölçüm, geçti/kaldı değil: KDV ayrıştırması fark sayılmaz,
    onaylı yevmiyede olmayan kayıtlar kendi satırında görünür, kalan fark kuruşu
    kuruşuna yazılır ve farkın olası kaynağı olan (bilanço hesabına yazılmış)
    kayıtlar yanında listelenir. Hiçbir rakamı değiştirmez, hiçbir şeyi engellemez.
    """
    from sqlalchemy import desc

    from app.models.report import Report, ReportFormat, ReportType
    from app.services.accounting.approved_journal import yukle as onayli_yukle
    from app.services.accounting.pnl_reconciliation import uzlastir
    from app.services.smmm_defensibility import DefensibilityError

    # The dashboard by type: the journal is also a JSON report, and is saved later.
    dash = (
        await db.execute(
            select(Report)
            .where(
                Report.job_id == job_id,
                Report.report_type == ReportType.FULL,
                Report.report_format == ReportFormat.JSON,
            )
            .order_by(desc(Report.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    pnl = ((dash.data if dash is not None else None) or {}).get("pnl")
    if not pnl:
        raise HTTPException(status_code=404, detail="Bu analiz için kâr/zarar sonucu bulunamadı.")
    try:
        journal, onayli = await onayli_yukle(db, job_id)
    except DefensibilityError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    disarida = [
        e for e in (journal.get("yevmiye_kayitlari") or [])
        if str(e.get("kayit_id") or "") in onayli.excluded
    ]
    return {"data": {"job_id": job_id, **uzlastir(pnl, onayli.entries, disarida)}, "error": None}


@router.get("/muhasebe/mizan/{job_id}")
async def mizan_ozet(
    job_id: str,
    job: AnalysisJob = Depends(owned_job),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Mizan, e-Defter ile aynı onaylı yevmiyeden.

    Otomatik kaydedilenler dahil; düzeltme yalnızca düzeltilen hesabın satırına
    uygulanır (karşı hesap — banka, kasa — değişmez); reddedilen ve hâlâ onay
    bekleyen kayıtlar girmez ve `haric_tutulan` altında sayılır.
    """
    from app.services.accounting.approved_journal import mizan as mizan_hesapla
    from app.services.accounting.approved_journal import yukle as onayli_yukle
    from app.services.smmm_defensibility import DefensibilityError

    try:
        _journal, onayli = await onayli_yukle(db, job_id)
    except DefensibilityError:
        return {
            "data": {
                "job_id": job_id,
                "mesaj": "Bu iş için muhasebe yevmiyesi bulunamadı.",
                "mizan": {},
                "toplam": {"borc": 0, "alacak": 0},
            },
            "error": None,
        }

    tablo = mizan_hesapla(onayli.entries)
    toplam_borc = sum(h["borc"] for h in tablo.values())
    toplam_alacak = sum(h["alacak"] for h in tablo.values())
    return {
        "data": {
            "job_id": job_id,
            "kayit_sayisi": len(onayli.entries),
            "haric_tutulan": {
                "reddedildi": sum(1 for v in onayli.excluded.values() if v == "reddedildi"),
                "bekliyor": sum(1 for v in onayli.excluded.values() if v == "bekliyor"),
            },
            # Entries in another currency than the journal's primary one: not in this trial balance (no
            # rate is kept), counted here; the accountant's packet lists them with their own totals.
            "para_birimi_disi": dict(onayli.left_out_currency),
            "mizan": tablo,
            "toplam": {
                "borc": toplam_borc,
                "alacak": toplam_alacak,
                "dengeli": toplam_borc == toplam_alacak,
            },
        },
        "error": None,
    }
