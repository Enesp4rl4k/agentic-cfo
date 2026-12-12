"use client";

import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";

/** Every query that reads the company ledger: they are asked again the moment the ledger write has finished. */
export const LEDGER_READERS: readonly (readonly string[])[] = [
  ["cash-radar"],
  ["monday-briefing"],
  ["ledger-summary"],
  ["dashboard"],
];

/** The ledger is written some seconds after an analysis reads "completed". */
export const refetchWhilePending = (pending: boolean): number | false => (pending ? 2_000 : false);

/**
 * Calls the ledger readers again when `pending` goes from true to false: the figures they hold were read
 * before this upload's rows existed. A missing field (an older backend) is `false`: nothing to wait for.
 */
export function useRefreshWhenLedgerDone(pending: boolean): void {
  const queryClient = useQueryClient();
  const was = useRef(false);
  useEffect(() => {
    if (was.current && !pending) {
      for (const key of LEDGER_READERS) void queryClient.invalidateQueries({ queryKey: [...key] });
    }
    was.current = pending;
  }, [pending, queryClient]);
}
