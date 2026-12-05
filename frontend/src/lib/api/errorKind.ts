export type ErrorCategory = "network" | "auth" | "notfound" | "agent" | "unknown";

/**
 * Which kind of failure an error is. The HTTP status the API client keeps on
 * the error comes first: a 401/403/404 with no readable `detail` carries no
 * words to match. The message keywords (English from the runtime, Turkish from
 * the API client) are the fallback for errors that have no status.
 */
export function classifyError(error: Error & { status?: number }): ErrorCategory {
  const status = error.status;
  if (status === 401 || status === 403) return "auth";
  if (status === 404) return "notfound";
  const msg = error.message?.toLowerCase() ?? "";
  if (
    msg.includes("fetch") || msg.includes("network") || msg.includes("econnrefused") || msg.includes("timeout") ||
    msg.includes("ulaşılamadı") || msg.includes("zamanında yanıt")
  ) {
    return "network";
  }
  if (
    msg.includes("401") || msg.includes("unauthorized") || msg.includes("forbidden") || msg.includes("403") ||
    msg.includes("oturum") || msg.includes("yetki")
  ) {
    return "auth";
  }
  if (msg.includes("404") || msg.includes("not found") || msg.includes("bulunamadı")) return "notfound";
  if (msg.includes("agent") || msg.includes("pipeline") || msg.includes("llm") || msg.includes("openai")) return "agent";
  return "unknown";
}
