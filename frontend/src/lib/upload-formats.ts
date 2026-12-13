/**
 * What the upload page accepts, in ONE place. It mirrors the server's allow-list
 * (`ALLOWED_EXTENSIONS` in backend/app/services/upload_service.py) and size limit (`MAX_UPLOAD_SIZE_MB`,
 * default 10); `backend/tests/test_taninmayan_dosya.py` fails when this file and the server disagree.
 * The page text, the file picker and the error panel all read it, so they cannot name different formats.
 */
export const UPLOAD_EXTENSIONS = [".csv", ".xlsx", ".xls", ".pdf", ".xml"] as const;
export const UPLOAD_MAX_MB = 10;

/** For the file picker's `accept`. */
export const UPLOAD_ACCEPT = UPLOAD_EXTENSIONS.join(",");
/** For a line of text: ".csv, .xlsx, .xls, .pdf, .xml". */
export const UPLOAD_FORMATS_TEXT = UPLOAD_EXTENSIONS.join(", ");
/** For a sentence: "CSV, XLSX, XLS, PDF, XML". */
export const UPLOAD_FORMATS_WORDS = UPLOAD_EXTENSIONS.map((e) => e.slice(1).toUpperCase()).join(", ");

/** True when the file's name ends in one of the accepted extensions (the server checks the content again). */
export function isAcceptedUploadName(name: string): boolean {
  const lower = name.toLowerCase();
  return UPLOAD_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

/**
 * Whether a failed upload's reason is about the file (format, size, content). 402 (the plan's monthly quota is used up)
 * and 503 (the usage meter cannot be read) are not: the error panel then shows the server's reason alone, without the
 * list of formats.
 */
export function isAboutTheFile(error: unknown): boolean {
  const e = error as { status?: number; timedOut?: boolean } | null;
  // A timeout says nothing about the file either: the connection was too slow, and the file may even have arrived.
  return e?.status !== 402 && e?.status !== 503 && e?.timedOut !== true;
}
