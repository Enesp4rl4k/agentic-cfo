"use client";

import { useQuery } from "@tanstack/react-query";
import { getWeeklyChange } from "@/lib/api/weekly-change";

export const WEEKLY_CHANGE_KEY = ["weekly-change"];

/** "Geçen haftadan bu yana ne değişti": one read, shared by whatever shows it. `enabled` is false for a read-only member (the route is closed to them). */
export function useWeeklyChange(enabled = true) {
  return useQuery({ queryKey: WEEKLY_CHANGE_KEY, queryFn: getWeeklyChange, enabled });
}
