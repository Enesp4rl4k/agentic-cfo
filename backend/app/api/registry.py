"""
Router registry — single place that maps every FastAPI router to its tag and prefix.

SOLID-3: Extracted from main.py to follow the Open/Closed Principle.
Adding a new feature module only requires appending an entry here —
main.py never changes for new routes.

Usage (in main.py):
    from app.api.registry import register_routers
    register_routers(app)
"""
from __future__ import annotations

from fastapi import FastAPI

# Each entry: (import_path, attr_name, tag)
# Loaded lazily so import errors are isolated per-router.
_ROUTERS = [
    ("app.api.upload",              "router", "upload"),
    ("app.api.stream",              "router", "stream"),
    ("app.api.analysis",            "router", "analysis"),
    ("app.api.auth",                "router", "auth"),
    ("app.api.password_reset",      "router", "auth"),            # forgot / reset password (public)
    ("app.api.email_verification",  "router", "auth"),            # verify e-mail / resend (public)
    ("app.api.benchmark",           "router", "benchmark"),
    ("app.api.open_banking",        "router", "open-banking"),
    ("app.api.causal",              "router", "causal"),
    ("app.api.efatura",             "router", "e-fatura"),
    ("app.api.sensitivity",         "router", "sensitivity"),
    ("app.api.alerts",              "router", "alerts"),
    ("app.api.brief",               "router", "brief"),
    ("app.api.dashboard",           "router", "dashboard"),
    ("app.api.reports",             "router", "reports"),
    ("app.api.corrections",         "router", "corrections"),
    ("app.api.anomalies",           "router", "anomalies"),
    ("app.api.chat",                "router", "chat"),
    ("app.api.datasource",          "router", "datasource"),
    ("app.api.domain_analysis",     "router", "domain-analysis"),  # tek motor: gerçek veri ya da "veri yok"
    ("app.api.veri_baglama",        "router", "veri-baglama"),     # dosyayı bırak, sistem tanısın
    ("app.api.baslangic",           "router", "baslangic"),        # ilk kullanım: veriden okunan adımlar
    ("app.api.cto",                 "router", "cto"),
    ("app.api.ceo",                 "router", "ceo"),
    ("app.api.cmo",                 "router", "cmo"),
    ("app.api.coo",                 "router", "coo"),
    ("app.api.chro",                "router", "chro"),
    ("app.api.compliance",          "router", "compliance"),
    ("app.api.risk",                "router", "risk"),
    ("app.api.audit",               "router", "audit"),
    ("app.api.demo",                "router", "demo"),
    ("app.api.org",                 "router", "org"),
    ("app.api.size_profile",        "router", "org"),                         # company size answers + confirmed profile
    ("app.api.materiality",         "router", "org"),                         # materiality threshold: proposal, acknowledgement, override
    ("app.api.briefing_recipients", "router", "org"),                         # the briefing also to the accountant (a recorded preference)
    ("app.api.smmm_workload",       "router", "smmm"),                        # the accountant's workload across companies
    ("app.api.pilot",               "router", "pilot"),
    ("app.api.monday_briefing",     "router", "briefing"),  # Pazartesi Bülteni
    ("app.api.context",             "router", "context"),
    ("app.api.semantic",            "router", "semantic"),
    ("app.api.notifications",       "router", "notifications"),
    ("app.api.agent_jobs",          "router", "agent-jobs"),
    ("app.api.integrations_github", "router", "integrations"),
    ("app.api.connectors",          "router", "connectors"),      # Connector Platform (Faz 13)
    ("app.api.runs",                "router", "runs"),            # Agent run ledger (Faz 14)
    ("app.api.authority",           "router", "authority"),       # Yetki Matrisi / Delegation of Authority
    ("app.api.related_party",       "router", "related-parties"), # İlişkili Taraf Sicili
    ("app.api.institutionalization", "router", "institutionalization"),  # Kurumsallaşma Endeksi
    ("app.api.smmm_defensibility",  "router", "smmm-defensibility"),  # SMMM audit-defence packet (#4)
    ("app.api.muhasebe",            "router", "muhasebe"),         # MUHASEBE-6
    ("app.api.counterfactual",      "router", "counterfactual"),   # S6
    ("app.api.cascade",             "router", "cascade"),          # Cascade Risk Simulator
    ("app.api.multidomain_cf",      "router", "multidomain-cf"),  # Multi-Domain Counterfactual
    ("app.api.swot",                "router", "swot"),             # SWOT Analysis
    ("app.api.risk_cascade",        "router", "risk-cascade"),     # Risk + Cascade Koprusu
    ("app.api.cross_domain",             "router", "cross-domain"),            # Cross-Domain Intelligence Hub
    ("app.api.erp_integrations",         "router", "erp"),                     # ERP Integrations (Parasut, Logo Tiger)
    ("app.api.intelligence",             "router", "intelligence"),             # Temporal + Negotiation API
    ("app.api.advanced_intelligence",    "router", "advanced"),                 # NL-Simulate + Proactive + PDF
    ("app.api.smmm_benchmark",           "router", "smmm-benchmark"),           # SMMM Portal + Benchmark
    ("app.api.ws_stream",                "router", "ws"),                       # WebSocket token streaming
    ("app.api.smmm_onay",               "router", "smmm-onay"),                 # SMMM Onay Workflow
    ("app.api.email_ingest",            "router", "email"),                      # Email Parser + Ingest
    ("app.api.sso",                     "router", "sso"),                        # SSO / OAuth2 (SEC-1)
    ("app.api.compliance_gdpr",         "router", "compliance-gdpr"),            # KVKK / GDPR (SEC-3)
    ("app.api.org_erasure",             "router", "org-erasure"),                # KVKK Md.7: whole-organisation erasure (two-step)
    ("app.api.member_erasure",          "router", "member-erasure"),             # KVKK Md.7/11: one person's erasure (pseudonymous retention)
    ("app.api.privacy",                 "router", "privacy"),                    # KVKK: the personal-data map
    ("app.api.privacy_data",            "router", "privacy-data"),               # KVKK: export, retention, notices, the settings screen
    ("app.api.data_downloads",         "router", "privacy-data"),               # owner CSV downloads: ledger rows, open items
    ("app.api.security",                "router", "security"),                   # SOC2 + IP whitelist (SEC-4/5)
    ("app.api.analytics",               "router", "analytics"),                  # AN-1..6: TCMB, Monte Carlo, WC, Cohort
    ("app.api.integrations_extended",   "router", "integrations-ext"),           # INT-2,4,5,6: OB, Ecom, Sheets, Webhook
    ("app.api.agent_graph",             "router", "agent-graph"),                 # AGENT-2: Pipeline graph visualization
    ("app.api.billing",                 "router", "billing"),                     # STRIPE: Subscription plans
    ("app.api.data_quality",            "router", "data-quality"),                # DQ-1/2/3: CSV validation + auto-mapping
    ("app.api.comparison",              "router", "comparison"),                  # DQ-4: Multi-period comparison
    ("app.api.sync_schedules",          "router", "sync"),                        # DQ-5: Scheduled sync
    ("app.api.negotiation",             "router", "negotiation"),                 # L2: Agent consensus + conflict detection
    ("app.api.compliance_extended",     "router", "compliance-extended"),         # L3: SOX/ISO 27001/GDPR Article 30-33
    ("app.api.ws_alerts",               "router", "ws-alerts"),                   # M1: WebSocket org-channel + alert history
    ("app.api.reports_pdf",             "router", "reports-pdf"),                  # M2: PDF report generation (WeasyPrint)
    ("app.api.system",                  "router", "system"),                       # Global management/ops health
    ("app.api.ops",                     "router", "ops"),                          # /ready (readiness) and /version, no user
    ("app.api.actions",                 "router", "actions"),                      # Human-in-the-Loop Action Execution
    ("app.api.bot_webhooks",            "router", "bot-webhooks"),                  # WhatsApp & Slack Bot Inbound Webhooks
    ("app.api.data_freshness",          "router", "data-freshness"),                # Org-level "as of" — shared with packet + OKR
    ("app.api.ledger",                  "router", "ledger"),                        # Plan v9 K1: company ledger
    ("app.api.held_rows",               "router", "held-rows"),                     # Rows held for a person; confirm the company currency
    ("app.api.receivable_chase",        "router", "receivable-chase"),              # Bu hafta: the owner's "chased it" mark on an overdue receivable
    ("app.api.weekly_change",          "router", "weekly-change"),               # Bu hafta: "Geçen haftadan bu yana ne değişti" (salt okunur)
    ("app.api.weekly_summary",         "router", "weekly-summary"),               # Bu hafta: "Hazırlanan özetler", the record that a summary was prepared for paper
    ("app.api.reminder_drafts",         "router", "reminder-drafts"),              # Tahsilat hatırlatması taslağı: text the owner copies; nothing is sent (writers)
    ("app.api.customers",               "router", "customers"),                    # Müşteri kartı: one page per customer, measured facts, contact details the owner types in
    ("app.api.cek_senet",               "router", "cek-senet"),                     # Çek ve senetler: the owner's entries, status from data only
    ("app.api.cek_senet_toplu",         "router", "cek-senet-toplu"),               # Çek ve senetler: bulk entry from a pasted table or a sheet, writers only
    ("app.api.musavir_paketi",          "router", "musavir-paketi"),                # Müşavir aylık paketi: the month-end workbook, preview then download (writers)
    ("app.api.ledger_aliases",          "router", "ledger-aliases"),                # G23: counterparty aliases, undo of a confirmed match
    ("app.api.plan_changes",            "router", "plan-changes"),                  # Payment plan changes: propose, a senior executive decides
    ("app.api.decision_records",        "router", "decision-records"),              # Decision record: who decided what, when, on which evidence (read-only)
    ("app.api.decision_history",       "router", "decision-history"),              # Karar geçmişi: karar, o an gösterilen, sonra olanlar, dışa aktarım (salt okunur)
    ("app.api.decisions",               "router", "decisions"),                     # Karar Defteri: record → expected → outcome
    ("app.api.decision_outcomes",       "router", "decisions"),                     # Bülten kararlarının sonradan banka kaydında görünen sonucu (salt okunur)
    ("app.api.macro",                   "router", "macro"),                         # TCMB EVDS & Macro Stress Testing
    ("app.api.triggers",                "router", "triggers"),                      # Tetikleyici Motoru CRUD + audit (P4-4)
]

_API_PREFIX = "/api/v1"


def register_routers(app: FastAPI) -> None:
    """
    Import and register all API routers onto the FastAPI app.

    Import errors for individual routers are caught and logged so a broken
    optional module (e.g. integrations_github) doesn't crash the whole server.
    """
    import importlib
    import logging
    logger = logging.getLogger(__name__)

    registered: list[str] = []
    skipped: list[str] = []
    for module_path, attr, tag in _ROUTERS:
        try:
            module = importlib.import_module(module_path)
            router = getattr(module, attr)
            app.include_router(router, prefix=_API_PREFIX, tags=[tag])
            registered.append(module_path)
        except ImportError as exc:
            logger.warning("Skipping router %s — import error: %s", module_path, exc)
            skipped.append(module_path)
        except AttributeError as exc:
            logger.warning("Skipping router %s — attribute error: %s", module_path, exc)
            skipped.append(module_path)

    logger.info(
        "Router registry loaded: registered=%d skipped=%d",
        len(registered),
        len(skipped),
    )
    if skipped:
        logger.warning("Router registry skipped modules: %s", ", ".join(skipped))
