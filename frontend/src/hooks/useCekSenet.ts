"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getCekSenet } from "@/lib/api/cek-senet";

/** One query serves the page and the line on /bu-hafta. */
export const CEK_KEY = ["cek-senet"];

/** The server's HTTP status of a failed request, when it has one. */
export function statusOf(error: unknown): number | undefined {
  return (error as { response?: { status?: number } } | null)?.response?.status;
}

/** `enabled: false` asks nothing (a read-only member is not admitted to this list). A refusal (401/403/404) is not retried. */
export function useCekSenet(enabled = true) {
  const usual = useQueryClient().getDefaultOptions().queries?.retry; // the app's own retry rule, for everything but a refusal
  return useQuery({
    queryKey: CEK_KEY,
    queryFn: getCekSenet,
    enabled,
    retry: (count, error) => {
      if ([401, 403, 404].includes(statusOf(error) ?? 0)) return false;
      if (typeof usual === "function") return usual(count, error);
      if (typeof usual === "number") return count < usual;
      return usual ?? count < 3;
    },
  });
}
