"""Tax agent: dates come from `tax_calendar`; no tax amount is computed; what the books say was paid is a fact."""
import pytest

from app.agents.state import AgentRunConfig
from app.agents.tax_agent import NOT_COMPUTED_REASON, _paid_taxes, _payment_calendar, run_tax
from app.services.tax_calendar import period_deadline


def _tx(category: str, amount: int, tx_type: str = "expense", day: str = "2024-03-10") -> dict:
    return {"category": category, "amount_cents": amount, "type": tx_type, "transaction_date": day}


class TestPaymentCalendar:
    def test_no_amount_is_given_to_any_deadline(self):
        for p in _payment_calendar("2024-03"):
            assert p["amount"] is None and p["amount_status"] == "hesaplanmadı"

    def test_quarterly_tax_only_in_a_quarter_end_month(self):
        assert "gecici_vergi" in {p["tax_type"] for p in _payment_calendar("2025-03")}
        assert "gecici_vergi" not in {p["tax_type"] for p in _payment_calendar("2025-02")}

    def test_fourth_quarter_exists_only_from_2025(self):
        assert "gecici_vergi" not in {p["tax_type"] for p in _payment_calendar("2024-12")}
        assert "gecici_vergi" in {p["tax_type"] for p in _payment_calendar("2025-12")}

    def test_december_wraps_to_january(self):
        kdv = next(p for p in _payment_calendar("2025-12") if p["tax_type"] == "kdv")
        assert kdv["due_date"].startswith("2026-01")

    def test_calendar_sorted_by_due_date(self):
        dates = [p["due_date"] for p in _payment_calendar("2026-03")]
        assert dates == sorted(dates)

    def test_every_entry_carries_its_rule_source_and_verified_flag(self):
        for p in _payment_calendar("2026-06"):
            d = period_deadline(p["tax_type"], 2026, 6)
            assert d is not None
            assert p["due_date"] == d.due.isoformat() and p["verified"] is d.verified
            assert p["source_url"].startswith("https://") and p["checked_on"] == d.rule.checked_on.isoformat()
            assert p["verification_label"].startswith(("doğrulandı", "doğrulanmadı — mali müşavirinize"))
            assert p["applicability"]

    def test_invalid_reference_month_does_not_crash(self):
        assert isinstance(_payment_calendar("invalid"), list)


class TestPaidTaxes:
    def test_sums_ledger_tax_payments_only(self):
        paid = _paid_taxes([
            _tx("tax_payment", 100_00), _tx("tax", 50_00, day="2024-04-02"), _tx("rent", 999_00),
            _tx("tax_payment", 7_00, tx_type="income"),
        ])
        assert paid["total"] == 150_00 and paid["row_count"] == 2 and paid["basis"] == "ledger"
        assert paid["by_month"] == {"2024-03": 100_00, "2024-04": 50_00}


class TestRunTax:
    async def test_no_transactions_skips(self):
        result = await run_tax({"transactions": []}, AgentRunConfig())
        assert result.ok and result.patch == {"tax": None}

    async def test_block_has_no_estimated_amounts(self):
        txs = [_tx("revenue", 1_000_000, "income"), _tx("salary", 300_000), _tx("tax_payment", 20_000)]
        tax = (await run_tax({"transactions": txs, "pnl": {"ebitda": 500_000}}, AgentRunConfig())).patch["tax"]
        assert tax["estimate_basis"] == "not_computed"
        assert tax["not_computed"]["reason"] == NOT_COMPUTED_REASON
        assert not ({"vat", "withholding", "corporate", "total_tax_burden"} & set(tax))
        assert tax["paid"]["total"] == 20_000
        assert tax["reference_month"] == "2024-03"
        assert "hesaplanmadı" in tax["narrative"]

    @pytest.mark.parametrize("month", ["2024-03", "2025-12"])
    async def test_calendar_belongs_to_the_last_month_of_the_data(self, month: str):
        tax = (await run_tax({"transactions": [_tx("revenue", 1, "income", f"{month}-05")]}, AgentRunConfig())).patch["tax"]
        assert tax["reference_month"] == month and tax["payment_calendar"]
