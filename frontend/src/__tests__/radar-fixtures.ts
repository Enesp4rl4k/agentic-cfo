import { noBasis, openingCashFixture } from "./dashboard-mocks";

export const week = (n: number, over: Record<string, unknown> = {}) => ({
  week: n,
  start_date: `2025-01-${String(1 + 7 * (n - 1)).padStart(2, "0")}`,
  end_date: `2025-01-${String(7 * n).padStart(2, "0")}`,
  inflow_cents: 0,
  outflow_cents: 0,
  net_cents: 0,
  end_balance_cents: 0,
  receivables: [],
  payables: [],
  inflow_basis: noBasis,
  outflow_basis: noBasis,
  ...over,
});

export const radar = (over: Record<string, unknown> = {}) => ({
  anchor_date: "2025-01-01",
  starting_cash_cents: 100_000_00,
  starting_cash_as_of: "2025-01-01",
  opening_cash: openingCashFixture,
  weeks: [
    week(1, { end_balance_cents: 100_000_00 }),
    week(2, { inflow_cents: 50_000_00, net_cents: 50_000_00, end_balance_cents: 150_000_00 }),
    week(3, { outflow_cents: 30_000_00, net_cents: -30_000_00, end_balance_cents: 120_000_00 }),
  ],
  shortfall: null,
  overdue_receivables: [],
  overdue_payables_cents: 0,
  undated_receivables_cents: 0,
  undated_payables_cents: 0,
  beyond_horizon_cents: 0,
  other_currency_items: 0,
  not_included: ["Kira, maaş gibi düzenli ödemeler", "Vergi ve SGK yükümlülükleri", "Çek ve senetler"],
  other_currency_balances: [],
  unproven_statements: [],
  runway: null,
  ...over,
});

export const runway = (over: Record<string, unknown> = {}) => ({
  status: "computed",
  message: "31 Mart 2026 ekstresindeki bakiyeye göre kasa ₺120.000,00. Bu hızla nakit yaklaşık 4,0 ay yeter.",
  months_needed: 3,
  months_used: 3,
  runway_months: 4,
  level: "warning",
  basis: "known",
  ...over,
});
