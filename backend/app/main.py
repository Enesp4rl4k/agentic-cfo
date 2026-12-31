import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import exc as sa_exc
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.registry import register_routers
from app.config import get_settings
from app.core.docs_exposure import docs_urls
from app.core.log_safe import exc_summary, validation_summary
from app.middleware.audit import AuditLogMiddleware
from app.middleware.local_pilot_guard import LocalPilotGuardMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_id import (
    RequestIDMiddleware,
    bind_request_id,
    install_log_record_factory,
)
from app.middleware.security_headers import SecurityHeadersMiddleware

logger = logging.getLogger(__name__)
settings = get_settings()

# Initialize telemetry early (before any imports that use loggers)
from app.services.telemetry import initialize_telemetry

install_log_record_factory()  # every log record carries request_id (None outside a request)
initialize_telemetry(
    log_level=os.environ.get("LOG_LEVEL", "INFO"),
    json_logs=os.environ.get("LOG_FORMAT", "json").lower() == "json",
)

# Initialize Sentry (PROD-2) — graceful if DSN not configured
from app.services.sentry_monitoring import init_sentry

init_sentry(settings)

# ── SEC-7: Security validation (centralised in config.validate_production_security) ──
# In prod (USE_SQLITE=False) this raises ValueError and prevents startup.
# In dev (USE_SQLITE=True) it emits warnings only so local dev is not blocked.
try:
    settings.validate_production_security()
except ValueError as _sec_err:
    logger.critical("STARTUP ABORTED — production security check failed: %s", str(_sec_err))  # log-guard: ok sentences we wrote about settings
    raise SystemExit(1) from _sec_err

# ── Wider production preflight (app/core/preflight.py) ────────────────────────
# Fatal findings (placeholder secrets, demo mode, wildcard CORS, localhost links, ...) stop startup in
# production; degraded states (no mail sender, no LLM key, no error tracking) are logged as warnings.
from app.core.preflight import enforce_or_exit

enforce_or_exit(settings, process="api")

# The erasure tombstone on every database write of company data (app/services/privacy/write_guard.py).
from app.services.privacy import write_guard as _write_guard

_write_guard.install()


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan.

    SQLite (dev): create_all ensures tables exist without running Alembic.
    PostgreSQL (prod): skip create_all — run `alembic upgrade head` in CI/CD.
    """
    # Register all models so SQLAlchemy sees them before create_all
    import app.models.agent_conflict
    import app.models.agent_job
    import app.models.agent_run
    import app.models.alert_preference
    import app.models.alert_rule
    import app.models.analysis_job
    import app.models.anomaly
    import app.models.audit_log
    import app.models.authority_policy
    import app.models.canonical_eng_signal
    import app.models.canonical_transaction
    import app.models.cash_radar_snapshot
    import app.models.category_rule
    import app.models.company_context
    import app.models.company_semantic_snapshot
    import app.models.compliance_extended
    import app.models.connector_connection
    import app.models.data_source
    import app.models.defensibility_packet
    import app.models.email_verification
    import app.models.erp_integration
    import app.models.in_app_notification
    import app.models.institutionalization_snapshot
    import app.models.llm_call_log
    import app.models.organization
    import app.models.outbox_message
    import app.models.password_reset
    import app.models.pilot
    import app.models.rag_chunk
    import app.models.related_party
    import app.models.report
    import app.models.smmm_onay
    import app.models.smmm_portal
    import app.models.sync_run
    import app.models.sync_schedule
    import app.models.transaction
    import app.models.trigger
    import app.models.user  # noqa: F401
    from app.database import Base, engine
    from app.scheduler import start_scheduler, stop_scheduler
    from app.services import monday_email_queue

    if not (settings.whatsapp_verify_token and settings.whatsapp_app_secret):
        logger.warning(
            "WhatsApp webhook disabled: WHATSAPP_VERIFY_TOKEN and WHATSAPP_APP_SECRET must both be set."
        )

    # SOLID-4: create_all only in SQLite dev mode
    if settings.use_sqlite:
        from app.core.dev_schema import sync_dev_schema

        async with engine().begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            # create_all never adds a column to a table that already exists,
            # so a developer's database older than the models failed on the
            # first query naming a new column. Adds only; never drops.
            await conn.run_sync(sync_dev_schema, Base.metadata)
        logger.info("SQLite: tables ensured via create_all.")
    else:
        logger.info("PostgreSQL mode: skipping create_all — expecting Alembic migrations.")
        from app.core.schema_guard import enforce_schema_at_startup

        await enforce_schema_at_startup(settings)  # exit 1 when the schema is behind (production-like only)

    # Production: a configured durable checkpointer that cannot be built stops startup (no per-process fallback).
    from app.agents.checkpointer import verify_checkpointer

    await asyncio.to_thread(verify_checkpointer)

    start_scheduler("api")
    monday_email_queue.register("api")  # nothing while MONDAY_EMAIL_ENABLED is off
    yield
    stop_scheduler()
    from app.core.background import drain

    await drain()  # the audit rows of the last requests are still being written: before the engine goes, not after
    await engine().dispose()
    logger.info("Database engine disposed.")


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI CFO API",
    description="Agentic financial analysis — P&L, Cash Flow, Forecasting.",
    version="0.1.0",
    lifespan=lifespan,
    **docs_urls(settings),
)

# ── SEC: Security Headers (OWASP) ─────────────────────────────────────────────
app.add_middleware(SecurityHeadersMiddleware)

# ── PERF: GZip Compression for payloads > 1KB ────────────────────────────────
app.add_middleware(GZipMiddleware, minimum_size=1000)

# ── SEC-4: Rate limiting ──────────────────────────────────────────────────────
app.add_middleware(RateLimitMiddleware)

# ── Audit logging ─────────────────────────────────────────────────────────────
app.add_middleware(AuditLogMiddleware)

# ── Request ID — just inside CORS (which must stay outermost, see test_orm_footguns) ──
# Everything inside it (rate limiter 429s, audit, routes, error handlers) carries X-Request-ID. A CORS preflight is
# answered by CORS itself, outside this middleware, and carries none: nothing is logged for it either.
app.add_middleware(RequestIDMiddleware)

# ── Local pilot mode: only this computer may talk to the API (no-op unless the mode is active; core/local_pilot.py) ──
app.add_middleware(LocalPilotGuardMiddleware)

# ── SEC: Host header allow-list (empty = off; just inside CORS, outside everything else; production requires it, see core/preflight.py) ──
if settings.allowed_host_list:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_host_list)

# ── SEC-5: Hardened CORS ──────────────────────────────────────────────────────
# Registered LAST on purpose. Starlette runs middleware in reverse registration
# order, so the last one added is the outermost. CORS used to sit *inside* the
# rate limiter, which meant a 429 short-circuited before CORS could run: the
# response went out with no Access-Control-Allow-Origin, the browser reported an
# opaque CORS failure instead of a 429, and the client could not read the
# Retry-After this very config already tries to expose.
#
# Outermost also means preflight OPTIONS are answered here and never reach the
# limiter — a browser's own preflight should not spend a user's request budget.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization", "Content-Type", "X-API-Key",
        "X-Audit-Reason", "X-Requested-With",
        "Accept", "Accept-Language", "Cache-Control",
    ],
    # A browser hands JavaScript only the CORS-safelisted response headers
    # unless the server names the others here. Everything the client is meant
    # to read has to be on this list, and anything set but missing from it is
    # a header the browser silently drops — see
    # tests/test_cors_exposed_headers.py, which keeps the two in step.
    expose_headers=[
        # Rate limiting: without these a 429 cannot tell the client when to retry.
        "X-RateLimit-Limit", "X-RateLimit-Remaining", "Retry-After", "X-RateLimit-Reset",
        # Downloads. The server names files deliberately — GİB's e-Defter
        # convention among them — and without this the browser cannot see the
        # name, so every download in the app fell back to a filename the client
        # guessed.
        "Content-Disposition",
        # e-Defter: what was produced, and the fact that it cannot be filed.
        "X-EDefter-Entry-Count", "X-EDefter-Line-Count", "X-EDefter-SHA256",
        "X-EDefter-Filable", "X-EDefter-Unfilable-Code",
        # Entries left out of a statutory export because they are in another currency (USD=3).
        "X-Para-Birimi-Disi",
        # Berat preview: which defter it was derived from, and what it says.
        "X-EDefter-Berat-Of", "X-EDefter-Berat-Unique-ID", "X-EDefter-Berat-Size-MiB",
        "X-EDefter-KDV-Unverified",
        # Journal listing — deliberately not an e-Defter, and it says so.
        "X-Yevmiye-Entry-Count", "X-Yevmiye-SHA256", "X-Not-A-GIB-Filing",
        # Board deck size, so the UI can show it before opening the file.
        "X-PDF-Size-KB",
        # The pilot user quotes it to support (istek kimliği); the same value is in every log line of the request.
        "X-Request-ID",
    ],
    max_age=600,
)

# ── SEC-8: Global Exception Handlers (Prevent traceback leakage) ──────────────
from fastapi import Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.platform.model_gateway import (
    LLMBudgetExceeded,
    LLMDisabled,
    LLMEgressRefused,
    LLMProviderBusy,
    LLMUnavailable,
)
from app.services.pdf import PDFRenderError


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Where and which rule only: `errors()` carries the rejected input (a row, a name, an amount).
    logger.warning("Validation error on %s %s: %s", request.method, request.url.path, validation_summary(exc.errors()))
    return JSONResponse(
        status_code=422,
        content={
            "data": None,
            "error": "Geçersiz istek parametreleri",
            "details": exc.errors(),
            "status_code": 422,
        },
    )


def _http_error_sentence(detail: object) -> str:
    """The sentence a refusal carries: the text itself, or the `message` of a structured detail (the plan-limit
    refusal says why in `detail["message"]`); "İstek hatası" only when the detail holds no readable sentence."""
    if isinstance(detail, str):
        return detail
    if isinstance(detail, dict):
        said = detail.get("message")
        if isinstance(said, str) and said.strip():
            return said
    return "İstek hatası"


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "data": None,
            "error": _http_error_sentence(exc.detail),
            "details": exc.detail if not isinstance(exc.detail, str) else None,
            "status_code": exc.status_code,
        },
        # Only Retry-After survives (the lockout in services/login_guard.py); other headers were never forwarded.
        headers={k: v for k, v in (exc.headers or {}).items() if k.lower() == "retry-after"},
    )


def _service_unavailable(error: str, code: str) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"data": None, "error": error, "error_code": code, "status_code": 503},
    )


# A missing external service is not an internal error (plan v7 §P0 / W3): chat
# with no LLM key and a PDF with no rendering engine were unhandled 500s.
@app.exception_handler(LLMUnavailable)
async def llm_unavailable_handler(request: Request, exc: LLMUnavailable):
    logger.warning("LLM unavailable on %s %s: %s", request.method, request.url.path, exc)
    if isinstance(exc, LLMEgressRefused):  # masked mode failed closed: nothing was sent, and it says why
        return _service_unavailable(f"{exc} Sayısal analizler etkilenmez.", "llm_egress_refused")
    if isinstance(exc, LLMBudgetExceeded):  # the token budget is used up (or could not be checked): not a missing key
        return _service_unavailable(
            f"Yapay zekâ adımı atlandı ({exc.reason_tr}). Sayısal analizler etkilenmez; sohbet ve anlatı özellikleri "
            "kota yenilenene kadar kapalı.",
            "llm_budget_exceeded",
        )
    if isinstance(exc, LLMDisabled):  # a choice of this company or of the operator, not a missing key
        return _service_unavailable(
            "Yapay zekâya veri gönderimi kapalı (LLM_DATA_MODE=off). "
            "Sayısal analizler etkilenmez; sohbet ve anlatı özellikleri bu ayarla kapalı.",
            "llm_disabled",
        )
    return _service_unavailable(
        "Yapay zekâ modeli şu an kullanılamıyor (yapılandırılmamış). "
        "Sayısal analizler etkilenmez; sohbet ve anlatı özellikleri geçici olarak kapalı.",
        "llm_unavailable",
    )


LLM_BUSY_RETRY_AFTER_SECONDS = 60  # a per-minute provider limit resets within it


# The provider is rate limiting us (429) or kept failing after the retries: the same request works a little later.
# It was a bare RuntimeError, so the user got the generic 500. The provider's own text is logged by type only.
@app.exception_handler(LLMProviderBusy)
async def llm_provider_busy_handler(request: Request, exc: LLMProviderBusy):
    logger.warning("LLM provider busy on %s %s: status=%s %s", request.method, request.url.path, exc.status_code, exc_summary(exc))
    limited = exc.status_code == 429
    response = _service_unavailable(
        ("Yapay zekâ sağlayıcısı şu an çok yoğun (istek sınırına ulaşıldı)." if limited
         else "Yapay zekâ sağlayıcısı şu an yanıt vermiyor.")
        + " Bir dakika kadar bekleyip yeniden deneyin. Sayısal analizler etkilenmez.",
        "llm_rate_limited" if limited else "llm_provider_busy",
    )
    response.headers["Retry-After"] = str(LLM_BUSY_RETRY_AFTER_SECONDS)
    return response


@app.exception_handler(PDFRenderError)
async def pdf_render_error_handler(request: Request, exc: PDFRenderError):
    logger.warning("PDF engine unavailable on %s %s: %s", request.method, request.url.path, exc)
    return _service_unavailable(
        "PDF üretilemiyor: PDF motoru bu sunucuda kullanılamıyor. "
        "Raporun kendisi dashboard'da ve Excel çıktısında mevcut.",
        "pdf_engine_unavailable",
    )


# A database that is down, restarting, out of connections or too slow is a temporary condition, not a bug: 503 with
# Retry-After and one plain sentence. Programming errors (bad SQL, a misused session, a constraint) stay 500: a handler
# that swallowed them would hide defects behind "try again". InterfaceError is the driver's own misuse unless the
# connection was lost (`connection_invalidated`), so only that case counts as an outage.
DB_RETRY_AFTER_SECONDS = 10
DB_UNAVAILABLE_MESSAGE = (
    "Veritabanına şu an ulaşılamıyor. Bu geçici bir durum; birkaç saniye sonra tekrar deneyin. "
    "Verileriniz etkilenmedi."
)


def _db_unavailable(request: Request, exc: Exception) -> JSONResponse:
    rid = bind_request_id(request.scope)
    logger.error("Database unavailable on %s %s: %s", request.method, request.url.path, exc_summary(exc))
    return JSONResponse(
        status_code=503,
        content={
            "data": None, "error": DB_UNAVAILABLE_MESSAGE, "error_code": "database_unavailable",
            "status_code": 503, "request_id": rid,
        },
        headers={"Retry-After": str(DB_RETRY_AFTER_SECONDS), **({"X-Request-ID": rid} if rid else {})},
    )


@app.exception_handler(sa_exc.OperationalError)
async def db_operational_error_handler(request: Request, exc: sa_exc.OperationalError):
    return _db_unavailable(request, exc)


@app.exception_handler(sa_exc.TimeoutError)  # the connection pool had none to give within pool_timeout
async def db_pool_timeout_handler(request: Request, exc: sa_exc.TimeoutError):
    return _db_unavailable(request, exc)


@app.exception_handler(sa_exc.InterfaceError)
async def db_interface_error_handler(request: Request, exc: sa_exc.InterfaceError):
    if exc.connection_invalidated:
        return _db_unavailable(request, exc)
    return await global_unhandled_exception_handler(request, exc)  # driver misuse: a defect, still a 500


def _cors_headers_for(request: Request) -> dict[str, str]:
    """This answer is built outside the CORS middleware: without these headers the browser calls a 500 "network error"
    and the page tells the person the connection is down while the server did answer."""
    origin = request.headers.get("origin")
    if origin and origin in settings.cors_origins:
        return {"Access-Control-Allow-Origin": origin, "Access-Control-Allow-Credentials": "true", "Vary": "Origin"}
    return {}


@app.exception_handler(ResponseValidationError)
async def response_validation_handler(request: Request, exc: ResponseValidationError):
    """The server built an answer its own schema refuses: a defect of ours. The log names WHERE (for example
    "response.data.weeks.3.receivables.0.expected_date:string_type"), so the row shape that broke it can be found."""
    logger.error("Response refused by its schema on %s %s at %s", request.method, request.url.path, validation_summary(exc.errors()))
    return await global_unhandled_exception_handler(request, exc)


@app.exception_handler(Exception)
async def global_unhandled_exception_handler(request: Request, exc: Exception):
    # Runs in ServerErrorMiddleware, outside RequestIDMiddleware: re-bind the ID for the log line and add the header.
    rid = bind_request_id(request.scope)
    # Class and frames, not the message or the traceback text: a parser or a statement builds its message from the row.
    logger.error("CRITICAL UNHANDLED ERROR on %s %s: %s", request.method, request.url.path, exc_summary(exc))
    contact = get_settings().support_contact.strip()  # an address or URL when the operator set one; never invented
    message = "Beklenmeyen bir hata oluştu. Lütfen biraz sonra tekrar deneyin; sorun sürerse bize yazın."
    if contact:
        message += f" Bize ulaşın: {contact}."
    if rid:
        message += f" Hata kodu: {rid}"
    return JSONResponse(
        status_code=500,
        content={
            "data": None,
            "error": message,
            "status_code": 500,
            "request_id": rid,
        },
        headers={**({"X-Request-ID": rid} if rid else {}), **_cors_headers_for(request)},
    )


# ── SOLID-3: Register all routers via registry ────────────────────────────────
register_routers(app)


@app.get("/health", tags=["health"])
async def health() -> dict:
    return {"status": "ok"}
