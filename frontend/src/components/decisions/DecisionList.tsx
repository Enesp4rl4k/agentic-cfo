"use client";

import { Badge } from "@/components/ui/badge";
import { useI18n } from "@/hooks/useI18n";
import type { DecisionEntry } from "@/lib/api/decisionRecords";
import { kindLabel, outcomeLabel, type MemberNames } from "@/lib/decision-history";

export type { MemberNames };

/** The server's own words for a snapshot ("Durum: İnceleme bekliyor"): the record's raw keys are never shown. */
function Snapshot({ label, lines }: Readonly<{ label: string; lines: readonly string[] | undefined }>) {
  if (!lines?.length) return null;
  return (
    <div>
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="m-0 text-sm">
        {lines.map((line) => (
          <span key={line} className="mr-3 inline-block">{line}</span>
        ))}
      </dd>
    </div>
  );
}

/** One row per decision: when, who (or which rule), what kind, what outcome, and the basis on demand. */
export function DecisionList({
  entries,
  names = {},
  onOpenHistory,
}: {
  entries: DecisionEntry[];
  names?: MemberNames;
  onOpenHistory?: (entry: DecisionEntry) => void;
}) {
  const { t } = useI18n();
  const d = t.decisionLog;
  return (
    <ul className="m-0 flex list-none flex-col gap-2 p-0">
      {entries.map((e) => {
        const who =
          e.decided_via === "rule"
            ? `${d.viaRule}: ${e.rule_id ?? ""}`
            : e.decided_via === "system"
              ? d.viaSystem
              : (e.decided_by && names[e.decided_by]) || d.unknownPerson;
        return (
          <li key={e.id} className="rounded-md border border-border p-3">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <time dateTime={e.decided_at} className="text-muted-foreground">
                {new Date(e.decided_at).toLocaleString()}
              </time>
              <span className="font-medium">{kindLabel(d, e.kind)}</span>
              <Badge variant="outline">{outcomeLabel(d, e.outcome)}</Badge>
              <span className="text-muted-foreground">{who}</span>
              {onOpenHistory && (
                <button type="button" className="ml-auto text-xs underline" onClick={() => onOpenHistory(e)}>
                  {d.historyOpen}
                </button>
              )}
            </div>
            {e.decided_via === "rule" && e.rule_id && (
              <p className="m-0 mt-1 text-xs text-muted-foreground">{d.ruleNote.replace("{id}", e.rule_id)}</p>
            )}
            {e.supersedes_id && <p className="m-0 mt-1 text-xs text-muted-foreground">{d.replaces}</p>}
            {e.superseded_by_id && <p className="m-0 mt-1 text-xs text-muted-foreground">{d.replacedBy}</p>}
            <details className="mt-1">
              <summary className="cursor-pointer text-xs text-muted-foreground">{d.detail}</summary>
              <dl className="m-0 mt-1 flex flex-col gap-1">
                {(e.reason || e.outcome === "rejected") && (
                  <div>
                    <dt className="text-xs font-medium text-muted-foreground">{d.reason}</dt>
                    <dd className="m-0 text-sm">{e.reason || t.decisionGuards.reasonNotGiven}</dd>
                  </div>
                )}
                <Snapshot label={d.before} lines={e.before_lines} />
                <Snapshot label={d.after} lines={e.after_lines} />
                {e.evidence_refs.length > 0 && (
                  <div>
                    <dt className="text-xs font-medium text-muted-foreground">{d.evidence}</dt>
                    <dd className="m-0 text-sm">{e.evidence_refs.map((r) => `${r.type} ${r.id.slice(0, 8)}`).join(", ")}</dd>
                  </div>
                )}
              </dl>
            </details>
          </li>
        );
      })}
    </ul>
  );
}
