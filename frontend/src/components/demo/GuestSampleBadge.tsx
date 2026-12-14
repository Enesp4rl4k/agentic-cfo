"use client";

import { useQuery } from "@tanstack/react-query";
import { useSession } from "next-auth/react";
import { useBeyondViewerScope } from "@/hooks/useBeyondViewerScope";
import { useI18n } from "@/hooks/useI18n";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * A persistent label for the guest demo workspace: the figures on this screen belong to a fictitious company,
 * and the pre-approved sample statement was approved by the demo setup, not by the system on its own.
 * It renders only when the API says this is a guest workspace with demo mode on (`demo_available`), never on a
 * real company's screens; while that is unknown it renders nothing.
 */
export function GuestSampleBadge() {
  const { t } = useI18n();
  const { data: session } = useSession();
  const token = session?.accessToken;
  const beyondViewer = useBeyondViewerScope(); // /demo/status is not on the viewer list; a read-only member is no guest
  const { data: guest } = useQuery({
    queryKey: ["demo-guest-status", token],
    enabled: Boolean(token) && beyondViewer,
    staleTime: 5 * 60_000,
    queryFn: async () => {
      try {
        const res = await fetch(`${API_BASE}/api/v1/demo/status`, { headers: { Authorization: `Bearer ${token}` } });
        if (!res.ok) return false;
        const json = await res.json();
        return json?.data?.demo_available === true;
      } catch {
        return false; // unknown is "not a guest": the label never appears on a guess
      }
    },
  });
  if (!guest) return null;
  return (
    <div
      role="note"
      data-testid="guest-sample-badge"
      className="space-y-0.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-900 dark:text-amber-200"
    >
      <p className="m-0 font-semibold">{t.demo.sampleLabel}</p>
      <p className="m-0">{t.demo.sampleApprovedNote}</p>
    </div>
  );
}
