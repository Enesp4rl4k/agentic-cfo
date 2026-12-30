"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "next-auth/react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";
import { formatDate } from "@/lib/format-date";
import { WEEK_ROUTE } from "@/lib/routes";
import { useCompanyContextStore } from "@/store/companyContext";
import { switchOrg } from "@/lib/api/orgs";
import { getSmmmWorkload, type WorkloadOrg } from "@/lib/api/scale";

/**
 * The companies the signed-in person is a member of, each with their role in it, the rows that wait for an answer
 * and how old the data is; for an `smmm` row also the approval queue, last month's close and briefing e-mails held
 * for their release. A read-only row offers no action, only the way into the company. Counts and dates only.
 */
export function SmmmWorkload() {
  const { t, locale } = useI18n();
  const w = t.scale.workload;
  const { update } = useSession();
  const { clearWorkspace } = useCompanyContextStore();
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const { data, isError } = useQuery({ queryKey: ["smmm-workload"], queryFn: getSmmmWorkload, retry: false });

  if (isError) return null;
  if (!data || data.organizations.length === 0) return null;

  async function go({ org_id: orgId, role }: WorkloadOrg) {
    setBusy(orgId);
    setFailed(false);
    try {
      await switchOrg(orgId);
      await update(); // the session still carries the role of the organisation just left
      clearWorkspace();
      // The approval queue is the accountant's screen; every other role lands on the company's week.
      window.location.assign(role === "smmm" ? "/smmm-onay" : WEEK_ROUTE);
    } catch {
      setBusy(null);
      setFailed(true);
    }
  }

  const lines = (o: WorkloadOrg) => [
    ...((o.pending_onay ?? 0) > 0 ? [w.onay.replace("{n}", String(o.pending_onay))] : []),
    ...(o.month_to_close ? [w.close.replace("{month}", o.month_to_close)] : []),
    ...((o.briefings_held ?? 0) > 0 ? [w.briefing.replace("{n}", String(o.briefings_held))] : []),
    // Outside the accountant's rows a zero is said as a zero: "nothing waits" would speak for queues not counted here.
    ...(o.open_rows > 0 || o.role !== "smmm" ? [`${t.baglan.onizleme.waitingTitle}: ${o.open_rows}`] : []),
  ];

  const dated = (label: string, iso: string | null) =>
    label.replace("{date}", iso ? formatDate(iso, locale) : t.analytics.macro.noData);

  const roleName = (role: string) => (t.orgSwitcher.roles as Record<string, string | undefined>)[role] ?? role;

  return (
    <Card className="space-y-3 p-4">
      <div>
        <h2 className="text-base font-semibold">{w.title}</h2>
        {/* The sentence says "only companies you are the accountant of": shown only when that is so. */}
        {data.organizations.every((o) => o.role === "smmm") && (
          <p className="m-0 text-xs text-muted-foreground">{w.subtitle}</p>
        )}
      </div>
      {data.total_waiting === 0 ? (
        <p className="m-0 text-sm text-muted-foreground">{w.empty}</p>
      ) : (
        <p className="m-0 text-sm font-medium">{w.total.replace("{n}", String(data.total_waiting))}</p>
      )}
      <ul className="space-y-2">
        {data.organizations.map((o) => (
          <li key={o.org_id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border p-3">
            <div className="min-w-0">
              <p className="m-0 flex flex-wrap items-center gap-2 text-sm font-medium">
                {o.name}
                <span className="rounded border border-border px-1.5 text-xs font-normal text-muted-foreground">
                  {roleName(o.role)}
                </span>
              </p>
              {lines(o).length === 0 ? (
                <p className="m-0 text-xs text-muted-foreground">{w.nothing}</p>
              ) : (
                lines(o).map((line) => (
                  <p key={line} className="m-0 text-xs text-muted-foreground">{line}</p>
                ))
              )}
              <p className="m-0 text-xs text-muted-foreground">
                {dated(t.customers.bankLine, o.last_bank_movement_on)}
              </p>
              <p className="m-0 text-xs text-muted-foreground">
                {dated(t.roleDashboards.cfo.body.lastAnalysis, o.last_upload_on)}
              </p>
            </div>
            <Button variant="outline" className="min-h-[44px]" disabled={busy !== null} onClick={() => void go(o)}>
              {w.switch}
            </Button>
          </li>
        ))}
      </ul>
      {failed && <p role="alert" className="m-0 text-sm text-destructive">{w.failed}</p>}
    </Card>
  );
}
