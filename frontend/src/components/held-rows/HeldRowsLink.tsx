"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useI18n } from "@/hooks/useI18n";
import { listHeldRows } from "@/lib/api/heldRows";

/**
 * "N rows wait for your review", linking to the list; renders nothing when none wait. `incomplete`: the link stands beside
 * figures those rows are not in, so it says first that the figures are incomplete.
 */
export function HeldRowsLink({ jobId, incomplete = false }: Readonly<{ jobId?: string | null; incomplete?: boolean }>) {
  const { t } = useI18n();
  const { data } = useQuery({
    queryKey: ["held-rows", jobId ?? "all"],
    queryFn: () => listHeldRows(jobId ?? undefined),
  });
  const count = data?.length ?? 0;
  if (count === 0) return null;
  const text = (jobId ? t.heldRows.linkJob : t.heldRows.linkWaiting).replace("{count}", String(count));
  const link = (
    <Link
      href={jobId ? `/bekleyen-kayitlar?job=${jobId}` : "/bekleyen-kayitlar"}
      className="inline-block text-sm font-medium underline underline-offset-2"
    >
      {text}
    </Link>
  );
  if (!incomplete) return link;
  return (
    <div role="note" className="space-y-1 rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm">
      <p className="font-medium">{t.heldRows.figuresIncomplete}</p>
      {link}
    </div>
  );
}
