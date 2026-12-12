/**
 * What went wrong at sign-in, as a short code NextAuth carries from `authorize()` to the login page, and the
 * sentence the person reads. Nothing here depends on whether the address exists: a wrong password and an
 * unknown address stay one answer.
 */
export const RATE_LIMITED = "rate_limited";
export const LOGIN_UNAVAILABLE = "login_unavailable";
export const EMAIL_UNVERIFIED = "email_unverified";

/** `rate_limited` or `rate_limited:45` (seconds the server asked to wait). */
export function rateLimitedCode(retryAfter: string | null | undefined): string {
  const seconds = Number.parseInt(retryAfter ?? "", 10);
  return Number.isFinite(seconds) && seconds > 0 ? `${RATE_LIMITED}:${Math.min(seconds, 3600)}` : RATE_LIMITED;
}

/** The sign-in failure code for a backend answer that is not a success and not a plain wrong password; else null. */
export function loginFailureCode(status: number, retryAfter: string | null | undefined): string | null {
  if (status === 429) return rateLimitedCode(retryAfter);
  if (status >= 500) return LOGIN_UNAVAILABLE;
  return null;
}

/** The sentence for a code from `signIn()`'s `error`; the generic wrong-password one for anything else. */
export function loginErrorMessage(code: string | undefined): string {
  if (code && (code === RATE_LIMITED || code.startsWith(`${RATE_LIMITED}:`))) {
    const seconds = Number.parseInt(code.split(":")[1] ?? "", 10);
    let wait = "bir dakika";
    if (Number.isFinite(seconds) && seconds > 0) {
      wait = seconds < 60 ? `${seconds} saniye` : `${Math.ceil(seconds / 60)} dakika`;
    }
    return `Çok fazla deneme yapıldı. Lütfen ${wait} sonra tekrar deneyin.`;
  }
  if (code === LOGIN_UNAVAILABLE) return "Şu anda giriş yapılamıyor, biraz sonra tekrar deneyin.";
  return "E-posta veya şifre hatalı. Lütfen tekrar deneyin.";
}
