/**
 * The sentence the server writes when a file's analysis is queued ("Analiz başlatıldı.") is a progress notice: true while
 * the file is being read, stale once the result card below it has the counts. It is dropped only then, and only when the
 * server's own `dispatch` says the analysis was started (a failed or skipped start keeps its sentence).
 */
const STARTED = "Analiz başlatıldı.";

export function settledMessage(message: string | undefined, dispatch: string | undefined, settled: boolean): string | undefined {
  if (!settled || !message || (dispatch !== "queued" && dispatch !== "inline")) return message;
  const rest = message.split(STARTED).join("").replace(/\s{2,}/g, " ").trim();
  return rest || undefined;
}
