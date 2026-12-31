import axios from "axios";
import { getSession, signOut } from "next-auth/react";
import { REFRESH_FAILED, REFRESH_RETRYING } from "@/lib/authRefresh";
import { sessionExpiredLoginUrl } from "@/lib/safeCallback";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const apiClient = axios.create({
  baseURL: `${API_URL}/api/v1`,
  timeout: 30_000,
  headers: { "Content-Type": "application/json" },
});

/** An upload carries a whole file over the person's own connection: 120 s (10 MB at 1 Mbps is about 80 s), not the 30 s of a JSON call. */
export const UPLOAD_TIMEOUT_MS = 120_000;

// ── Words the user can read ───────────────────────────────────────────────────
// The product is Turkish: whatever this client has to say itself (the server
// said nothing readable, or never answered) is Turkish too. They live here, not
// in the i18n messages, for now; move them there when that file is free.
export const API_MESSAGES = {
  sessionExpired: "Oturumunuzun süresi doldu. Lütfen yeniden giriş yapın.",
  network:
    "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edip yeniden deneyin.",
  timeout: "Sunucu zamanında yanıt vermedi. Lütfen biraz sonra yeniden deneyin.",
  // An upload that timed out may still have been received: do not send the person into a blind second upload.
  uploadTimeout:
    "Dosyanın yüklenmesi beklenenden uzun sürdü. Dosya sunucuya ulaşmış olabilir: yeniden yüklemeden önce soldaki “Son analizler” listesine bakın. Orada görünmüyorsa bağlantınızı kontrol edip yeniden yükleyin.",
  invalidInput:
    "Girdiğiniz bilgilerde bir sorun var. Alanları kontrol edip yeniden deneyin.",
  unknown: "Beklenmeyen bir sorun oluştu. Lütfen yeniden deneyin.",
  // The billing page's own fallbacks (see above: not in the i18n messages yet).
  billingLoad: "Fatura bilgileri yüklenemedi. Lütfen sayfayı yenileyip yeniden deneyin.",
  checkoutUrl: "Ödeme sayfası açılamadı. Lütfen yeniden deneyin.",
  checkout: "Ödeme başlatılamadı. Lütfen yeniden deneyin.",
  portalUrl: "Abonelik yönetim sayfası açılamadı. Lütfen yeniden deneyin.",
  portal: "Abonelik yönetim sayfası açılamadı. Lütfen yeniden deneyin.",
} as const;

/**
 * The sentence for a failed request: the server's own `detail` when it is
 * text (the API answers in Turkish), else a Turkish fallback by cause. axios'
 * own English ("Network Error", "timeout of 30000ms exceeded") never reaches
 * a screen.
 */
export function apiErrorMessage(error: unknown): string {
  const e = error as {
    code?: string;
    response?: { data?: { detail?: unknown; details?: unknown; error?: unknown } };
  } | null;
  const data = e?.response?.data;
  const detail = data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const said = (detail as { message?: unknown }).message;
    if (typeof said === "string" && said.trim()) return said;
  }
  if (Array.isArray(detail)) return API_MESSAGES.invalidInput;
  // The API's envelope carries a structured refusal (the plan limit) as `details`, with its sentence in `message`.
  const details = data?.details;
  if (details && typeof details === "object" && !Array.isArray(details)) {
    const said = (details as { message?: unknown }).message;
    if (typeof said === "string" && said.trim()) return said;
  }
  if (typeof data?.error === "string" && data.error.trim()) return data.error;
  if (e?.code === "ECONNABORTED" || e?.code === "ETIMEDOUT") return API_MESSAGES.timeout;
  if (!e?.response) return API_MESSAGES.network;
  return API_MESSAGES.unknown;
}

/** What `apiErrorMessage` answers when the server gave no readable sentence of its own. */
const CLIENT_FALLBACKS: readonly string[] = [
  API_MESSAGES.network, API_MESSAGES.timeout, API_MESSAGES.invalidInput, API_MESSAGES.unknown,
];

/** A timed-out upload becomes the sentence that points at the recent-analyses list; any other error is passed on as it is. */
export function uploadTimeoutError(e: unknown): unknown {
  if ((e as { timedOut?: boolean } | null)?.timedOut) {
    return Object.assign(new Error(API_MESSAGES.uploadTimeout), { code: "upload_timeout", timedOut: true });
  }
  return e;
}

/** The login page for an expired session, carrying the page the person was on so they come back to it. */
function expiredLoginUrl(): string {
  return sessionExpiredLoginUrl(window.location);
}

// ── Request: attach NextAuth access_token ─────────────────────────────────────
function sessionExpired(): never {
  void signOut({ redirect: false })
    .catch(() => null)
    .finally(() => {
      window.location.href = expiredLoginUrl();
    });
  throw new Error(API_MESSAGES.sessionExpired);
}

apiClient.interceptors.request.use(async (config) => {
  const session = await getSession().catch(() => null); // can fail in SSR
  // The refresh token could not be traded for a new access token: sending the
  // old one would only earn a 401.
  if (session?.error === REFRESH_FAILED && typeof window !== "undefined") sessionExpired();
  // The refresh could not reach the server: the session is still good, but this request has no valid token.
  // Say so as a connection problem (no sign-out); the next request asks for the refresh again.
  if (session?.error === REFRESH_RETRYING) throw Object.assign(new Error(API_MESSAGES.network), { status: undefined });
  const token = session?.accessToken;
  if (token) {
    config.headers = config.headers ?? {};
    config.headers["Authorization"] = `Bearer ${token}`;
  }
  return config;
});

// ── Response: unwrap envelope + handle 401 ────────────────────────────────────
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const status = error.response?.status;

    // Session expired or invalid token — sign out and redirect to login
    if (status === 401 && typeof window !== "undefined") {
      try {
        await signOut({ redirect: false });
        window.location.href = expiredLoginUrl();
      } catch {
        // signOut failed — still redirect
        window.location.href = expiredLoginUrl();
      }
      return Promise.reject(new Error(API_MESSAGES.sessionExpired));
    }

    const message = apiErrorMessage(error);
    // Still an Error, but it keeps the status: a caller that must tell "not
    // allowed" (403, with a reason worth showing) from "could not reach the
    // server" can.
    // `code`: the server's machine-readable reason (`error_code`), for a caller that must branch on it.
    const code = typeof error.response?.data?.error_code === "string" ? error.response.data.error_code : undefined;
    const timedOut = error.code === "ECONNABORTED" || error.code === "ETIMEDOUT";
    // `serverSaid`: the message is the server's own sentence, not one of this client's fallbacks. A caller that has
    // a better sentence of its own for "the server gave no reason" can tell the two apart (`lib/api/errors.ts`).
    const serverSaid = !CLIENT_FALLBACKS.includes(message);
    return Promise.reject(Object.assign(new Error(message), { status, code, timedOut, serverSaid }));
  }
);

// ── streamUrl — an authenticated URL for EventSource ─────────────────────────
/**
 * EventSource cannot send an Authorization header, which is why the progress
 * stream used to take no user at all. The backend now wants a short-lived
 * ticket scoped to one job; ask for one right before each connect (tickets
 * expire, and a reconnect should not reuse a stale one).
 */
export async function streamUrl(jobId: string): Promise<string> {
  const res = await apiClient.post<{ data: { ticket: string } }>(
    `/stream/${jobId}/ticket`,
  );
  const ticket = encodeURIComponent(res.data.data.ticket);
  return `${API_URL}/api/v1/stream/${jobId}?ticket=${ticket}`;
}

// ── fetchWithAuth — for native fetch() calls (e.g. file downloads) ────────────
/**
 * Drop-in replacement for window.fetch() that attaches the current
 * NextAuth access token as a Bearer header.
 *
 * Use this instead of raw fetch() whenever calling authenticated endpoints,
 * e.g. PDF export, SSE streams, or any endpoint not going through apiClient.
 */
export async function fetchWithAuth(
  input: RequestInfo | URL,
  init: RequestInit = {}
): Promise<Response> {
  const session = await getSession().catch(() => null);
  const token = session?.accessToken;

  const headers = new Headers(init.headers as HeadersInit | undefined);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(input, { ...init, headers });

  // Mirror the 401 handling from the axios interceptor
  if (res.status === 401 && typeof window !== "undefined") {
    await signOut({ redirect: false }).catch(() => null);
    window.location.href = expiredLoginUrl();
  }

  return res;
}
