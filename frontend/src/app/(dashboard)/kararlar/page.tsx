"use client";

import { useState } from "react";
import { BeyondViewerOnly } from "@/components/ui/beyond-viewer-only";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { undoAccountAnswer, undoRowOrDuplicateAnswer } from "@/lib/api/accountQuestions";
import { apiErrorMessage } from "@/lib/api/client";
import { APPROVAL_AFFECTED_KEYS } from "@/hooks/useWaitingCounts";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHead } from "@/components/brand-app/PageHead";
import { DecisionDigest } from "@/components/decisions/DecisionDigest";
import { DecisionDrawer } from "@/components/decisions/DecisionDrawer";
import { DecisionHistoryRows } from "@/components/decisions/DecisionHistoryRows";
import { WeeklyDecisionOutcomes } from "@/components/decisions/WeeklyDecisionOutcomes";
import { useI18n } from "@/hooks/useI18n";
import { apiClient } from "@/lib/api/client";
import {
  downloadHistory,
  HISTORY_PAGE_SIZE,
  listHistory,
  SCAN_LIMIT,
  type HistoryFilters,
} from "@/lib/api/decisionHistory";
import { isForbidden } from "@/lib/forbidden";

type Member = { user_id: string; full_name?: string | null; email: string };

const FIELD = "h-9 rounded-md border border-input bg-transparent px-2 text-sm";

/** "Karar geçmişi": every decision taken through Tiphys, what was shown then, and the facts recorded since. */
/** A read-only member may not read the decision record: the screen says so and asks for nothing. */
export default function DecisionHistoryPage() {
  return <BeyondViewerOnly><DecisionHistory /></BeyondViewerOnly>;
}

function DecisionHistory() {
  const { t } = useI18n();
  const d = t.decisionLog;
  const h = d.history;
  const [filters, setFilters] = useState<HistoryFilters>({});
  const [page, setPage] = useState(0);
  const [openId, setOpenId] = useState<string | null>(null);
  const [exportFailed, setExportFailed] = useState(false);

  const members = useQuery({
    queryKey: ["org-members-names"],
    retry: false,
    staleTime: 60_000,
    queryFn: async () => {
      const res = await apiClient.get<{ data: { members: Member[] } }>("/org/members");
      return res.data.data.members;
    },
  });
  const names = Object.fromEntries((members.data ?? []).map((m) => [m.user_id, m.full_name || m.email]));

  const log = useQuery({ queryKey: ["decision-history", filters, page], queryFn: () => listHistory(filters, page), retry: false });
  const queryClient = useQueryClient();
  // Taking an account answer back reopens its question: the figures that read it are asked for again.
  const undo = useMutation({
    mutationFn: (row: { id: string; kind: string }) => (row.kind === "account_identity" ? undoAccountAnswer(row.id) : undoRowOrDuplicateAnswer(row.id)),
    onSuccess: () => {
      for (const key of [["decision-history"], ...APPROVAL_AFFECTED_KEYS]) queryClient.invalidateQueries({ queryKey: [...key] });
    },
  });
  const total = log.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / HISTORY_PAGE_SIZE));

  const change = (patch: Partial<HistoryFilters>) => {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(0);
  };
  const save = async (format: "csv" | "xlsx") => {
    setExportFailed(false);
    try {
      await downloadHistory(filters, format);
    } catch {
      setExportFailed(true);
    }
  };

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6 p-4 sm:p-8">
      <PageHead title={d.title} subtitle={d.subtitle} />

      <DecisionDigest />

      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-xs">
          {h.search}
          <input
            type="search"
            className={FIELD}
            maxLength={80}
            placeholder={h.searchPlaceholder}
            value={filters.q ?? ""}
            onChange={(e) => change({ q: e.target.value || undefined })}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs">
          {d.filterKind}
          <select className={FIELD} value={filters.kind ?? ""} onChange={(e) => change({ kind: e.target.value || undefined })}>
            <option value="">{d.allKinds}</option>
            {Object.entries(d.kinds).map(([k, label]) => (
              <option key={k} value={k}>{label}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs">
          {d.filterWho}
          <select className={FIELD} value={filters.decidedBy ?? ""} onChange={(e) => change({ decidedBy: e.target.value || undefined })}>
            <option value="">{d.everyone}</option>
            {Object.entries(names).map(([id, name]) => (
              <option key={id} value={id}>{name}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs">
          {h.filterCurrency}
          <input
            className={`${FIELD} w-24 uppercase`}
            maxLength={3}
            value={filters.currency ?? ""}
            onChange={(e) => change({ currency: /^[A-Za-z]{3}$/.test(e.target.value) ? e.target.value.toUpperCase() : undefined })}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs">
          {h.filterState}
          <select className={FIELD} value={filters.state ?? ""} onChange={(e) => change({ state: (e.target.value || undefined) as HistoryFilters["state"] })}>
            <option value="">{h.stateAny}</option>
            <option value="known">{h.stateKnown}</option>
            <option value="undetermined">{h.stateUndetermined}</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs">
          {d.filterFrom}
          <input type="date" className={FIELD} value={filters.since ?? ""} onChange={(e) => change({ since: e.target.value || undefined })} />
        </label>
        <label className="flex flex-col gap-1 text-xs">
          {d.filterTo}
          <input type="date" className={FIELD} value={filters.until ?? ""} onChange={(e) => change({ until: e.target.value || undefined })} />
        </label>
        <Button variant="outline" size="sm" onClick={() => { setFilters({}); setPage(0); }}>{d.clear}</Button>
        <span className="ml-auto flex items-center gap-2">
          <span className="text-xs text-muted-foreground">{h.exportLabel}</span>
          <Button variant="outline" size="sm" onClick={() => void save("csv")}>CSV</Button>
          <Button variant="outline" size="sm" onClick={() => void save("xlsx")}>Excel</Button>
        </span>
      </div>
      {exportFailed && <p role="alert" className="m-0 text-sm text-destructive">{h.exportFailed}</p>}

      {log.isLoading && <Skeleton aria-label={d.loading} className="h-24 w-full" />}
      {log.isError && (
        <p role="alert" className="m-0 text-sm text-destructive">{isForbidden(log.error) ? d.forbidden : d.failed}</p>
      )}
      {log.data && log.data.rows.length === 0 && (
        <p className="m-0 text-sm text-muted-foreground">{Object.keys(filters).length > 0 ? d.empty : h.emptyAll}</p>
      )}
      {log.data?.truncated && <p className="m-0 text-xs text-muted-foreground">{h.truncated.replace("{n}", String(SCAN_LIMIT))}</p>}
      {log.data && log.data.rows.length > 0 && (
        <>
          {undo.isError && <p role="alert" className="m-0 text-sm text-destructive">{`${h.undoFailed} ${apiErrorMessage(undo.error)}`}</p>}
          <DecisionHistoryRows rows={log.data.rows} names={names} onOpen={(r) => setOpenId(r.id)} onUndo={(r) => undo.mutate({ id: r.id, kind: r.kind })} />
          <nav className="flex items-center gap-3 text-sm" aria-label={d.page.replace("{n}", String(page + 1))}>
            <Button variant="outline" size="sm" disabled={page === 0} onClick={() => setPage(page - 1)}>{d.prev}</Button>
            <span>{d.page.replace("{n}", `${page + 1} / ${pages}`)}</span>
            <Button variant="outline" size="sm" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>{d.next}</Button>
          </nav>
        </>
      )}

      <WeeklyDecisionOutcomes />
      <DecisionDrawer id={openId} names={names} onClose={() => setOpenId(null)} />
    </div>
  );
}
