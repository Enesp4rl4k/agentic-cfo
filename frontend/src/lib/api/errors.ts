/**
 * Reading a failed request the way the shared client (`@/lib/api/client`) actually throws it.
 *
 * Its response interceptor drops the axios error and rejects with
 * `Error(message) + { status, code, timedOut, serverSaid }`:
 * `message` is the server's own sentence (`detail`, `details.message` or `error`) when it sent one, and `status`
 * is the HTTP status. There is no `.response` on it, so a screen that read `error.response.status` or
 * `error.response.data.error` never saw the server's refusal. The raw axios shape is still read here as a
 * fallback, for a call that did not go through the shared client.
 */
type Thrown = {
  status?: unknown;
  message?: unknown;
  serverSaid?: unknown;
  response?: { status?: unknown; data?: { detail?: unknown; error?: unknown } };
} | null;

/** The HTTP status of a failed request; undefined when the server never answered (no connection, a timeout). */
export function errorStatus(error: unknown): number | undefined {
  const e = error as Thrown;
  const status = e?.status ?? e?.response?.status;
  return typeof status === "number" ? status : undefined;
}

/**
 * The sentence the server gave for a refusal, or null when it gave none: the server did not answer, or it answered
 * with a status and no readable reason (`serverSaid: false`: the message is then the client's own fallback, and the
 * caller has a better sentence for its own action).
 */
export function serverSentence(error: unknown): string | null {
  const e = error as Thrown;
  if (typeof e?.status === "number" && e.serverSaid !== false && typeof e.message === "string" && e.message.trim()) return e.message;
  const data = e?.response?.data;
  for (const said of [data?.detail, data?.error]) {
    if (typeof said === "string" && said.trim()) return said;
  }
  return null;
}
