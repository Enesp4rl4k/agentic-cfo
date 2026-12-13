import { apiClient } from "@/lib/api/client";

// The owner's "Aradım / hatırlattım" mark on an overdue receivable (backend app/api/receivable_chase.py).
// It is the owner's statement, kept in the decision record; it changes no amount and no expected day.
// These routes are not in the generated pilot schema, so the shapes are written here.

export type ChaseMark = {
  open_item_id: string;
  /** The day the owner said it (ISO, the company's calendar). */
  chased_on: string;
  note: string | null;
};

export type ReceivableChases = {
  /** Whether this person may make or take back a mark (writers); others see none. */
  can_mark: boolean;
  marks: ChaseMark[];
};

interface Envelope<T> {
  data: T;
  error: string | null;
}

export async function getReceivableChases(): Promise<ReceivableChases> {
  const res = await apiClient.get<Envelope<ReceivableChases>>("/ledger/receivable-chases");
  return res.data.data;
}

export async function markReceivableChased(openItemId: string, note: string): Promise<ChaseMark> {
  const res = await apiClient.put<Envelope<ChaseMark>>(`/ledger/open-items/${openItemId}/chase`, {
    note: note.trim() || null,
  });
  return res.data.data;
}

export async function undoReceivableChase(openItemId: string): Promise<void> {
  await apiClient.delete(`/ledger/open-items/${openItemId}/chase`);
}
