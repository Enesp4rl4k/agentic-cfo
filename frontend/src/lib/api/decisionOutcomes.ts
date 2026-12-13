import { apiClient } from "@/lib/api/client";
import { OUTCOMES_PAGE_SIZE, type DecisionOutcomeRow } from "@/lib/decision-outcome";

// GET /decision-outcomes (backend app/api/decision_outcomes.py): the weekly-briefing decisions, newest first,
// each with what the bank data later shows. Read-only.

export interface OutcomesPage {
  rows: DecisionOutcomeRow[];
  total: number;
  offset: number;
}

export async function listDecisionOutcomes(offset = 0): Promise<OutcomesPage> {
  const res = await apiClient.get<{ data: DecisionOutcomeRow[]; meta: { total: number } }>("/decision-outcomes", {
    params: { limit: OUTCOMES_PAGE_SIZE, offset },
  });
  return { rows: res.data.data, total: res.data.meta.total, offset };
}
