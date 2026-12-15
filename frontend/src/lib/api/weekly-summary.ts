import { apiClient } from "@/lib/api/client";

// Haftalık özet çıktısı (backend app/api/weekly_summary.py): the record that a summary was prepared for paper.
// The sheet itself is made in the browser from the figures /bu-hafta reads; nothing is generated or sent here.

export type PreparedSummary = {
  id: string;
  /** The instant the record was made (ISO, UTC). */
  prepared_at: string;
  included: string[];
  hidden: string[];
  /** True when the sheet was printed with customer and supplier names replaced by placeholders. */
  names_hidden: boolean;
};

export type PreparedRow = PreparedSummary & { prepared_by: string | null };

export type PreparedList = { can_read: boolean; rows: PreparedRow[] };

export async function recordPreparedSummary(included: string[], hidden: string[], namesHidden = false): Promise<PreparedSummary> {
  const res = await apiClient.post<{ data: PreparedSummary }>("/weekly-summary/prepared", { included, hidden, names_hidden: namesHidden });
  return res.data.data;
}

export async function listPreparedSummaries(): Promise<PreparedList> {
  const res = await apiClient.get<{ data: PreparedList }>("/weekly-summary/prepared");
  return res.data.data;
}
