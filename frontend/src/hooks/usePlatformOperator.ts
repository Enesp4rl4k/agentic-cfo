"use client";

import { useEffect, useState } from "react";
import { apiClient } from "@/lib/api/client";

/**
 * Whether the signed-in person runs the platform (the operator list is a server setting).
 * `null` while it is not known yet, and when it could not be read: the pilot admin page and its menu
 * entry are for operators only, so "not known" offers neither. The server refuses everyone else anyway.
 */
export function usePlatformOperator(): boolean | null {
  const [operator, setOperator] = useState<boolean | null>(null);
  useEffect(() => {
    let cancelled = false;
    void apiClient
      .get<{ data: { is_platform_operator: boolean } }>("/pilot/me")
      .then((res) => {
        if (!cancelled) setOperator(Boolean(res.data?.data?.is_platform_operator));
      })
      .catch(() => {
        if (!cancelled) setOperator(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);
  return operator;
}
