"use client";

import { useQuery } from "@tanstack/react-query";
import { useBeyondViewerScope } from "@/hooks/useBeyondViewerScope";
import { getReviewQueue } from "@/lib/api/agentReview";
import { listHeldAnalyses } from "@/lib/api/heldAnalyses";
import { listAccountQuestions } from "@/lib/api/accountQuestions";
import { listHeldRows } from "@/lib/api/heldRows";
import { getPossibleDuplicates, getProposedSettlements } from "@/lib/api/ledger";
import { listPlanChanges } from "@/lib/api/planChanges";
import { followsItsRows, rowQuestions } from "@/lib/waiting-questions";
import { splitAccountQuestions } from "@/components/approvals/AccountFileQuestion";

// The query keys are the ones the approvals screen (/onay) and its sections use, so the screen, the
// menu badge and the setup page share one fetch and refresh together when a decision is made.
export const WAITING_KEYS = {
  analyses: ["held-analyses"],
  rows: ["held-rows", "all"],
  duplicates: ["ledger-duplicates"],
  settlements: ["ledger-settlements"],
  plans: ["plan-changes", "pending"],
  agents: ["agent-review-queue"],
  accounts: ["account-questions"],
} as const;

/**
 * Everything an approval changes: the waiting lists and counts, the radar and the company view. The setup
 * page (/baslangic) reloads its own state when opened, so it has no cached query to invalidate here.
 */
export const APPROVAL_AFFECTED_KEYS: readonly (readonly string[])[] = [
  ...Object.values(WAITING_KEYS),
  ["cash-radar"],
  ["monday-briefing"],
  ["ledger-summary"],
];

export type WaitingCounts = {
  /** Analyses that need their own answer (one that only waits for its rows follows the rows' answer). */
  analyses: number;
  /** Distinct QUESTIONS among the waiting rows: one currency question over 16 rows counts once. */
  rows: number;
  duplicates: number;
  settlements: number;
  plans: number;
  agents: number;
  /** Statement pairs nobody has said are one account or two. */
  accounts: number;
  /** Decisions waiting: the sum of the kinds above, each counted once. This is the number every screen and badge shows. */
  total: number;
  /** How many rows the waiting row questions hold (16 rows, one currency question). */
  rowsAffected: number;
  /** Rows held by the currency question alone. */
  currencyRows: number;
  /** Role results held because a step of the system failed: a status, never a question for the person. */
  technical: number;
  /** Some kind has not answered yet: "nothing waits" is not yet known. */
  loading: boolean;
  /** Some kind could not be read: its zero is "not known", and the screen must not say "nothing waits". */
  failed: boolean;
  /** Asks again for the kinds that failed. */
  retry: () => void;
};

/**
 * How many decisions wait for this person, by kind. A kind that cannot be read (a role without access, a
 * network error) counts as zero: this is a pointer to the approvals screen, which shows the real state.
 */
export function useWaitingCounts(enabled = true): WaitingCounts {
  const beyondViewer = useBeyondViewerScope(); // the queues are a writer's: a read-only member's are 403
  const options = { enabled: enabled && beyondViewer, staleTime: 30_000, retry: false, refetchOnWindowFocus: false } as const;
  const analyses = useQuery({ queryKey: WAITING_KEYS.analyses, queryFn: listHeldAnalyses, ...options });
  const rows = useQuery({ queryKey: WAITING_KEYS.rows, queryFn: () => listHeldRows(), ...options });
  const duplicates = useQuery({ queryKey: WAITING_KEYS.duplicates, queryFn: getPossibleDuplicates, ...options });
  const settlements = useQuery({ queryKey: WAITING_KEYS.settlements, queryFn: getProposedSettlements, ...options });
  const plans = useQuery({ queryKey: WAITING_KEYS.plans, queryFn: () => listPlanChanges("pending"), ...options });
  const agents = useQuery({ queryKey: WAITING_KEYS.agents, queryFn: getReviewQueue, ...options });

  const accounts = useQuery({ queryKey: WAITING_KEYS.accounts, queryFn: listAccountQuestions, ...options });

  const heldRows = rows.data ?? [];
  const questions = rowQuestions(heldRows);
  const counts = {
    analyses: analyses.data?.filter((a) => a.can_approve !== false && !followsItsRows(a)).length ?? 0,  // an analysis with no row has nothing to decide; one that only waits for its rows follows their answer
    rows: questions.questions,
    // One question per file when the rows were held for the same reason ("aynı hesap mı?"): 5 rows, 1 decision.
    duplicates: ((split) => split.groups.length + split.rest.length)(splitAccountQuestions(duplicates.data ?? [])),
    settlements: settlements.data?.length ?? 0,
    plans: plans.data?.changes.length ?? 0,
    agents: agents.data?.filter((a) => !a.technical).length ?? 0,  // a failed step is the system's fault: shown as a status, not asked
    accounts: accounts.data?.questions.length ?? 0,
  };
  const asked = [analyses, rows, duplicates, settlements, plans, agents, accounts];
  const loading = [analyses, rows, duplicates, settlements, plans, agents].some((q) => q.isLoading);
  const failed = asked.some((q) => q.isError);
  const retry = () => asked.filter((q) => q.isError).forEach((q) => void q.refetch());
  const technical = agents.data?.filter((a) => a.technical).length ?? 0;
  return {
    ...counts,
    total: Object.values(counts).reduce((a, b) => a + b, 0),
    rowsAffected: heldRows.length,
    currencyRows: questions.currencyRows,
    technical,
    loading,
    failed,
    retry,
  };
}
