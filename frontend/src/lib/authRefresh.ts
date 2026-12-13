/**
 * Keeping the backend access token fresh inside the NextAuth session.
 *
 * The backend's access token lives 30 minutes; the NextAuth session 7 days. The
 * frontend never called `/auth/refresh`, so 30 minutes after signing in the next
 * request got a 401 and the user was thrown back to the login page in the
 * middle of their work, with a valid 7-day refresh token in the cookie.
 *
 * `freshToken` runs in the NextAuth `jwt` callback, which every `getSession()`
 * passes through: shortly before the access token expires it trades the refresh
 * token for a new one. If that fails the session is marked, and the API client
 * signs the user out instead of sending a token the backend will refuse.
 */
import type { JWT } from "next-auth/jwt";

/** Refresh this long before the access token actually expires. */
export const REFRESH_MARGIN_MS = 60_000;

export const REFRESH_FAILED = "RefreshAccessTokenError";

/** The server could not be asked (network, timeout, 5xx): the refresh token is not refused, so the session is kept and the next read tries again. */
export const REFRESH_RETRYING = "RefreshAccessTokenRetrying";

/** Milliseconds since the epoch at which a JWT expires, or null if unreadable. */
export function tokenExpiry(jwt: string | undefined): number | null {
  if (!jwt) return null;
  const part = jwt.split(".")[1];
  if (!part) return null;
  try {
    const json = atob(part.replace(/-/g, "+").replace(/_/g, "/"));
    const exp = (JSON.parse(json) as { exp?: unknown }).exp;
    return typeof exp === "number" ? exp * 1000 : null;
  } catch {
    return null;
  }
}

type Fetch = (input: string, init: RequestInit) => Promise<Pick<Response, "ok" | "json"> & { status?: number }>;

/** The server looked at the refresh token and said no: sign-out is right. Anything else (network, timeout, 5xx, 429) is not a verdict. */
const REJECTED = new Set([400, 401, 403]);

/** Pauses between the tries of a refresh the server never answered: 3 tries in all, never a loop. */
export const REFRESH_RETRY_DELAYS_MS = [400, 1_200];
const ATTEMPT_TIMEOUT_MS = 4_000;

const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

export async function freshToken(
  token: JWT,
  {
    apiBase,
    now = Date.now(),
    fetchImpl = fetch,
    retryDelaysMs = REFRESH_RETRY_DELAYS_MS,
    sleep = wait,
  }: { apiBase: string; now?: number; fetchImpl?: Fetch; retryDelaysMs?: readonly number[]; sleep?: (ms: number) => Promise<void> },
): Promise<JWT> {
  const expiresAt = tokenExpiry(token.accessToken);
  // Unknown expiry: leave it to the backend's 401, as before.
  if (expiresAt === null || now < expiresAt - REFRESH_MARGIN_MS) return token;
  if (!token.refreshToken) return { ...token, error: REFRESH_FAILED };

  for (let attempt = 0; ; attempt++) {
    try {
      const res = await fetchImpl(`${apiBase}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: token.refreshToken }),
        signal: AbortSignal.timeout(ATTEMPT_TIMEOUT_MS),
      });
      if (res.ok) {
        const json = (await res.json()) as { data?: { access_token?: string } };
        const access = json?.data?.access_token;
        return access ? { ...token, accessToken: access, error: undefined } : { ...token, error: REFRESH_FAILED };
      }
      if (res.status !== undefined && REJECTED.has(res.status)) return { ...token, error: REFRESH_FAILED };
    } catch {
      /* the server could not be reached (or timed out): not a verdict on the refresh token */
    }
    if (attempt >= retryDelaysMs.length) break;
    await sleep(retryDelaysMs[attempt]);
  }
  // Still no answer: the session stays, the next session read tries again.
  return { ...token, error: REFRESH_RETRYING };
}
