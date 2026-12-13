"use client";

import Link from "next/link";
import { useSession } from "next-auth/react";
import { statusOf, useCekSenet } from "@/hooks/useCekSenet";
import { useI18n } from "@/hooks/useI18n";
import { hasRoleClass, isReadOnlyViewer } from "@/lib/roles";

/**
 * One line on /bu-hafta: how many cheques and notes fall due this week (today through the sixth day, as the radar's
 * first week). The link opens the page for those who may open it. A read-only member is not admitted to the list, so nothing is drawn for them.
 */
export function CekSenetLine() {
  const { t } = useI18n();
  const copy = t.cekSenet;
  const { data: session } = useSession();
  const viewer = isReadOnlyViewer(session?.user?.role);
  const { data, isLoading, isError, error } = useCekSenet(!viewer);
  // A read-only member is not admitted to this list (403): the line is simply not drawn, for them or on a refusal.
  if (viewer || isLoading || [401, 403].includes(statusOf(error) ?? 0)) return null;
  if (isError || !data) return <p className="m-0 text-xs text-muted-foreground">{copy.weekLineFailed}</p>;
  const count = data.items.filter((i) => i.group === "this_week" && i.status !== "matched").length;
  const line = copy.weekLine.replace("{count}", String(count));
  const mayOpen = hasRoleClass(session?.user?.role, "contributor");
  return (
    <p className="m-0 flex flex-wrap items-baseline gap-x-3 text-sm">
      <span>{line}</span>
      {mayOpen && (
        <Link href="/cek-senet" className="inline-flex min-h-[44px] items-center font-medium text-primary underline-offset-4 hover:underline">
          {copy.weekLineLink}
        </Link>
      )}
    </p>
  );
}
