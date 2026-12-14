"use client";

import { useQuery } from "@tanstack/react-query";
import { useSession } from "next-auth/react";
import { apiClient } from "@/lib/api/client";
import { useBeyondViewerScope } from "@/hooks/useBeyondViewerScope";

export type PlanInfo = {
  /** Plan id from the one resolver (backend usage_meter.get_org_subscription): free | pilot | starter | pro | enterprise. */
  plan: string;
  /** The name to show ("Pilot", "Ücretsiz", ...). */
  plan_name: string;
  status?: string | null;
  limits?: { max_uploads_per_month?: number | null } | null;
  /** False while no payment provider is configured: nobody is sent to a checkout that cannot complete. */
  checkout_available?: boolean;
  /** The operator's support contact (SUPPORT_CONTACT), when set. */
  support_contact?: string | null;
};

export const PLAN_KEY = ["billing-subscription"] as const;

async function fetchPlan(): Promise<PlanInfo | null> {
  const res = await apiClient.get("/billing/subscription");
  return (res.data?.data ?? res.data ?? null) as PlanInfo | null;
}

/**
 * Which plan the company is on, and whether it can be changed online. One shared request (React Query), read by the
 * sidebar, the workspace page and /billing, so they cannot disagree. While it loads, or if it cannot be read, nothing
 * is claimed: `checkoutAvailable` is false (no upgrade prompt) and `planName` is null.
 */
export function usePlan() {
  const { status } = useSession();
  const beyondViewer = useBeyondViewerScope(); // a read-only member is offered no plan and may not read it (403)
  const { data, isLoading } = useQuery<PlanInfo | null>({
    queryKey: PLAN_KEY,
    queryFn: fetchPlan,
    enabled: status === "authenticated" && beyondViewer,
    staleTime: 60_000,
    gcTime: 5 * 60_000,
    refetchOnWindowFocus: false,
    retry: false,
  });
  return {
    info: data ?? null,
    loading: status === "loading" || (status === "authenticated" && beyondViewer && isLoading),
    plan: data?.plan ?? null,
    planName: data?.plan_name ?? null,
    checkoutAvailable: data?.checkout_available === true,
    supportContact: data?.support_contact ?? null,
  };
}
