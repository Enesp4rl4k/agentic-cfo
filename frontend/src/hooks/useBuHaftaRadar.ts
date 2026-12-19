"use client";

import { useQuery } from "@tanstack/react-query";
import { useCurrencyFormat } from "@/hooks/useCurrencyFormat";
import { refetchWhilePending } from "@/hooks/useLedgerRefresh";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { getCashRadar } from "@/lib/api/ledger";
import { formatCurrency } from "@/lib/utils";

/** The radar's query key: /nakit-radari, /bulten and the approval screens share it, so one fetch serves them all. */
export const RADAR_KEY = ["cash-radar"];

/**
 * The cash radar as the sections of /bu-hafta read it: one shared query, and a money formatter in the
 * radar's own currency (the same one the radar screen uses), plus the organisation's locale.
 */
export function useBuHaftaRadar() {
  const orgFmt = useCurrencyFormat();
  const { org } = useOrgSettings();
  const locale = org?.locale || "tr-TR";
  const base = useQuery({
    queryKey: RADAR_KEY,
    queryFn: getCashRadar,
    // The ledger is written some seconds after an upload reads "completed": ask again until it is.
    refetchInterval: (q) => refetchWhilePending(q.state.data?.ledger_update === "guncelleniyor"),
  });
  // A radar that could not be computed answers 200 with its reason (`unavailable`): the sections show that, not empty figures.
  const unavailable = base.data?.unavailable ?? null;
  const query = unavailable ? { ...base, isError: true, unavailable } : base;
  const currency = query.data?.currency;
  const fmt = (value: number) => (currency ? formatCurrency(value, currency, locale) : orgFmt(value));
  return { query, fmt, locale };
}
