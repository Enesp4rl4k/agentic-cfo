"""
Tax Agent — Skill 8.

Sorumluluk: Muhasebe verisinden vergi takvimini ve defterde ödenmiş vergiyi gösterir.

Neyi hesaplar, neyi hesaplamaz:
1. Ödenmiş vergi — defterdeki `tax_payment` / `tax` satırları: bir olgudur (`paid`).
2. Vade tarihleri — yalnızca `app.services.tax_calendar`'dan (kuralı, kaynağı, doğrulandı bilgisiyle).
3. Vergi TUTARI hesaplanmaz. Eskiden KDV (%20), stopaj (%15), SGK (%22,5) ve kurumlar vergisi (%25)
   sabit oranlarla tahmin ediliyordu; hiçbir oranın kaynağı kayıtlı değildi ve tahmin indirimleri,
   devreden KDV'yi, zarar mahsubunu, istisnaları bilmez. Tutar yerine "hesaplanmadı" ve sebebi yazılır.

done_when: state['tax'] contains paid, payment_calendar (dates with their rule), narrative
"""
from __future__ import annotations

import logging
from typing import Any

from app.agents.state import AgentRunConfig, CFOState, SkillResult
from app.core.clock import business_month, business_today
from app.services.job_state import step_failed_message
from app.services.tax_calendar import deadline_record, period_deadline

logger = logging.getLogger(__name__)

NOT_COMPUTED = "hesaplanmadı"
NOT_COMPUTED_REASON = (
    "Vergi tutarı hesaplanmadı: sabit bir oranı işlem toplamına uygulamak indirimleri, devreden KDV'yi, "
    "zarar mahsubunu ve istisnaları bilemez ve bu oranların resmî kaynağı kayıtlı değildir. Tutarı beyannameden "
    "veya mali müşavirinizden alın. Defterde ödenmiş vergi kayıtları aşağıda ayrıca gösterilir."
)
APPLICABILITY_UNKNOWN = (
    "Bu vadenin şirketinize uygulanıp uygulanmadığı (KDV dönemi, işveren olup olmama, hesap dönemi) bilinmiyor."
)

_NAMES = {
    "kdv": "KDV (VAT)",
    "muhtasar": "Muhtasar / Stopaj (Withholding Tax)",
    "sgk": "SGK Prim",
    "gecici_vergi": "Geçici Vergi",
}


def _paid_taxes(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    """What the books say was actually paid: KDV, stopaj, SGK and geçici vergi
    payments (`tax_payment`, a balance-sheet movement) and P&L tax (`tax`).

    The other sections are estimates at fixed rates; this one is a fact, and
    the two used to be indistinguishable because only the estimate existed.
    """
    rows = [
        t for t in transactions
        if t.get("type") == "expense" and t.get("category") in ("tax_payment", "tax")
    ]
    by_month: dict[str, int] = {}
    for t in rows:
        month = str(t.get("transaction_date") or "")[:7]
        if month:
            by_month[month] = by_month.get(month, 0) + int(t.get("amount_cents", 0))
    return {
        "total": sum(int(t.get("amount_cents", 0)) for t in rows),
        "by_month": dict(sorted(by_month.items())),
        "row_count": len(rows),
        "basis": "ledger",
    }


def _donem(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    """The months the figures cover. They are totals over this whole period."""
    aylar = sorted({
        str(t.get("transaction_date"))[:7] for t in transactions if t.get("transaction_date")
    })
    return {"start": aylar[0], "end": aylar[-1], "months": len(aylar)} if aylar else {
        "start": None, "end": None, "months": 0,
    }



def _payment_calendar(reference_month: str) -> list[dict[str, Any]]:
    """The deadlines of the period `reference_month`, dates and sources from `tax_calendar`; no amounts."""
    try:
        year, month = int(reference_month[:4]), int(reference_month[5:7])
    except (ValueError, IndexError):
        today = business_today()  # never the machine's local clock
        year, month = today.year, today.month

    kinds = ["kdv", "muhtasar", "sgk"] + (["gecici_vergi"] if month % 3 == 0 else [])
    calendar: list[dict[str, Any]] = []
    for kind in kinds:
        deadline = period_deadline(kind, year, month)
        if deadline is None:
            continue
        calendar.append({
            **deadline_record(deadline),
            "type": _NAMES[kind],
            "description": f"{deadline.label}: {deadline.rule.name}",
            "amount": None,
            "amount_status": NOT_COMPUTED,
            "applicability": APPLICABILITY_UNKNOWN,
        })
    calendar.sort(key=lambda x: x["due_date"])
    bugun = business_today().isoformat()
    for p in calendar:
        p["status"] = "gecti" if p["due_date"] < bugun else "yaklasan"
    return calendar


def _tax_narrative(tax: dict[str, Any]) -> str:
    takvim = tax.get("payment_calendar", [])
    yaklasan = sum(1 for p in takvim if p.get("status") == "yaklasan")
    unverified = sum(1 for p in takvim if not p.get("verified"))
    parts = ["Vergi tutarı hesaplanmadı; bu sayfa yalnızca vade tarihlerini ve defterde ödenmiş vergi kayıtlarını gösterir."]
    parts.append(
        f"{yaklasan} yaklaşan vade takvimde; tarihleri mali müşavirinizle teyit edin."
        if yaklasan else "Takvimdeki vadelerin hepsi geçmiş; güncel dönemin verisiyle yenileyin."
    )
    if unverified:
        parts.append(f"{unverified} vadenin tarihi resmî kaynakta doğrulanmadı.")
    return " ".join(parts)


# ── Entry point ───────────────────────────────────────────────────────────────

async def run_tax(
    state: CFOState,
    config: AgentRunConfig,
) -> SkillResult:
    """
    Tax Skill.
    done_when: state['tax']['payment_calendar'] is a list.
    """
    transactions = state.get("transactions", [])

    if not transactions:
        return SkillResult(
            ok=True,
            patch={"tax": None},
            confidence=1.0,
            detail="No transactions — tax calendar skipped.",
        )

    try:
        dates = [
            t.get("transaction_date", "")[:7]
            for t in transactions
            if t.get("transaction_date")
        ]
        reference_month = max(dates) if dates else business_month()

        tax: dict[str, Any] = {
            "period": _donem(transactions),
            "paid": _paid_taxes(transactions),
            # No tax AMOUNT is computed: only what the books show was paid, and the deadlines.
            "estimate_basis": "not_computed",
            "not_computed": {"status": NOT_COMPUTED, "reason": NOT_COMPUTED_REASON},
            "payment_calendar": _payment_calendar(reference_month),
            "reference_month": reference_month,
        }
        tax["narrative"] = _tax_narrative(tax)

        logger.info("Tax agent complete: job=%s deadlines=%d", state.get("job_id"), len(tax["payment_calendar"]))
        return SkillResult(
            ok=True,
            patch={"tax": tax},
            confidence=0.85,
            detail=f"Tax calendar built: {len(tax['payment_calendar'])} deadlines, amounts not computed.",
        )

    except Exception:
        logger.exception("Tax agent failed for job=%s", state.get("job_id"))
        return SkillResult(ok=False, detail=step_failed_message("Vergi"))
