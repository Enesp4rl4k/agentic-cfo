import { apiClient, UPLOAD_TIMEOUT_MS } from "@/lib/api/client";
import { downloadBlob } from "@/components/privacy/types";

// Çek ve senetlerin toplu girişi (backend app/api/cek_senet_toplu.py). Writers only. A preview writes nothing; the
// write takes the ticked rows and adds all of them or none. These routes are not in the generated pilot schema.

export type BulkStatus = "ok" | "missing" | "unreadable" | "possible_duplicate";

/** What each cell says, as text: what the owner pasted or typed, never a value the server guessed. */
export type BulkFields = {
  instrument: string;
  direction: string;
  counterparty: string;
  amount: string;
  currency: string;
  due: string;
  bank: string;
  number: string;
};

export type BulkRow = {
  /** The row's number in the pasted text or the file (the header is row 1). */
  row_no: number;
  fields: BulkFields;
  status: BulkStatus;
  messages: string[];
  duplicate_of: { kind: "existing"; id: string } | { kind: "file"; row_no: number } | null;
  /** The server's suggestion: only ready rows start ticked. */
  selected: boolean;
  allow_duplicate: boolean;
};

export type BulkRowIn = BulkFields & { row_no: number; allow_duplicate: boolean };

interface Envelope<T> {
  data: T;
  error: string | null;
}

type Preview = { rows: BulkRow[]; max_rows: number };

export async function previewBulkText(text: string): Promise<Preview> {
  const res = await apiClient.post<Envelope<Preview>>("/cek-senet/toplu/onizleme", { text });
  return res.data.data;
}

export async function previewBulkRows(rows: BulkRowIn[]): Promise<Preview> {
  const res = await apiClient.post<Envelope<Preview>>("/cek-senet/toplu/onizleme", { rows });
  return res.data.data;
}

export async function previewBulkFile(file: File): Promise<Preview> {
  const form = new FormData();
  form.append("file", file);
  const res = await apiClient.post<Envelope<Preview>>("/cek-senet/toplu/onizleme/dosya", form, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: UPLOAD_TIMEOUT_MS,
  });
  return res.data.data;
}

export async function writeBulk(rows: BulkRowIn[]): Promise<{ count: number; ids: string[] }> {
  const res = await apiClient.post<Envelope<{ count: number; ids: string[] }>>("/cek-senet/toplu", { rows });
  return res.data.data;
}

export async function downloadBulkTemplate(format: "xlsx" | "csv"): Promise<void> {
  await downloadBlob((path, config) => apiClient.get(path, config), `/cek-senet/toplu/sablon?format=${format}`, `cek-senet-sablon.${format}`);
}
