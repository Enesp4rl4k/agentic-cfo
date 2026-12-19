"use client";

import { useEffect, useRef } from "react";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";

/** Every query that reads the company ledger: they are asked again the moment the ledger write has finished. */
export const LEDGER_READERS: readonly (readonly string[])[] = [
  ["cash-radar"],
  ["monday-briefing"],
  ["ledger-summary"],
  ["dashboard"],
];

/**
 * One call for everything that was computed from the ledger, asked again after a write that changes a figure of the
 * route (a cheque added or cancelled, a row answered, a match settled). The radar and the briefing are two answers from
 * the same server computation: if only one is asked again, the screens name two different "first gap" weeks (prova 11).
 */
export function invalidateLedgerReaders(client: QueryClient): Promise<void[]> {
  return Promise.all(LEDGER_READERS.map((key) => client.invalidateQueries({ queryKey: [...key] })));
}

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
