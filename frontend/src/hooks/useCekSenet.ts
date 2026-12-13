"use client";

import { useQuery } from "@tanstack/react-query";
import { getCekSenet } from "@/lib/api/cek-senet";

/** One query serves the page and the line on /bu-hafta. */
export const CEK_KEY = ["cek-senet"];

export function useCekSenet() {
  return useQuery({ queryKey: CEK_KEY, queryFn: getCekSenet });
}
