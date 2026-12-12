/**
 * Where to go after signing in, taken from the `callbackUrl` query parameter.
 *
 * The parameter is written by whoever built the link, so it is not trusted: only a path on this site is used
 * (one `/`, no `//`, no backslash, no scheme). An absolute URL is accepted only when it is this site's own
 * origin (NextAuth's middleware writes one); it is reduced to its path. Anything else gives `fallback`.
 */
export function safeCallbackPath(raw: string | null | undefined, fallback: string, origin?: string): string {
  if (!raw) return fallback;
  let value = raw.trim();
  if (origin && value.startsWith(`${origin}/`)) value = value.slice(origin.length);
  if (!value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return fallback;
  if (/[\u0000-\u001f]/.test(value)) return fallback;
  // The login page itself is no destination: it would loop.
  if (value === "/auth/login" || value.startsWith("/auth/login?") || value.startsWith("/auth/login/")) return fallback;
  return value;
}

/** The login URL for a person whose session ran out, carrying the page they were on (when it is worth returning to). */
export function sessionExpiredLoginUrl(here: { pathname: string; search: string }): string {
  const base = "/auth/login?reason=session_expired";
  const back = safeCallbackPath(`${here.pathname}${here.search}`, "");
  if (!back || back.startsWith("/auth/")) return base;
  return `${base}&callbackUrl=${encodeURIComponent(back)}`;
}
