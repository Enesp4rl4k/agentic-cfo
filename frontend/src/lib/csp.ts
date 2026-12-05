/**
 * Content-Security-Policy for the frontend: a pure builder, used by `src/middleware.ts`.
 *
 * Scripts: a per-request nonce plus 'strict-dynamic'. Next 14 reads the nonce out of the request's own
 * Content-Security-Policy header and stamps it on its framework and flight-data scripts; the root layout
 * stamps the theme script from the `x-nonce` request header. Every page is rendered per request (the layout
 * reads cookies and headers), which a nonce needs: a prerendered page has no per-request value to carry.
 * No 'unsafe-inline' and, in production, no 'unsafe-eval'.
 *
 * Styles keep 'unsafe-inline': React `style={{}}` attributes (43 components), Radix and the chart
 * component's <style> element cannot carry a nonce. A style cannot run script; the strict part is script-src.
 *
 * connect-src is the page's own origin plus the one API origin (NEXT_PUBLIC_API_URL) as http(s) and as the
 * matching ws(s) for the alert socket. No wildcard, no third-party origin.
 */

export interface CspOptions {
  /** Per-request nonce (base64). */
  nonce: string;
  /** NEXT_PUBLIC_API_URL: the one origin besides the page's own that the browser may call. */
  apiUrl?: string;
  /** `next dev` needs eval for React refresh; production never gets it. */
  isDev?: boolean;
}

/** The API origin as the connect-src sources that reach it: http(s) and ws(s). Empty for a missing/invalid URL. */
export function apiConnectSources(apiUrl: string | undefined): string[] {
  if (!apiUrl) return [];
  let url: URL;
  try {
    url = new URL(apiUrl);
  } catch {
    return [];
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") return [];
  const ws = url.protocol === "https:" ? "wss:" : "ws:";
  return [url.origin, `${ws}//${url.host}`];
}

export function buildCsp({ nonce, apiUrl, isDev = false }: CspOptions): string {
  const scriptSrc = ["'self'", `'nonce-${nonce}'`, "'strict-dynamic'"];
  if (isDev) scriptSrc.push("'unsafe-eval'");
  const directives: [string, string[]][] = [
    ["default-src", ["'self'"]],
    ["script-src", scriptSrc],
    ["style-src", ["'self'", "'unsafe-inline'"]],
    ["img-src", ["'self'", "data:"]],
    ["font-src", ["'self'"]],
    ["connect-src", ["'self'", ...apiConnectSources(apiUrl)]],
    ["frame-src", ["'none'"]],
    ["frame-ancestors", ["'none'"]],
    ["base-uri", ["'self'"]],
    ["form-action", ["'self'"]],
    ["object-src", ["'none'"]],
  ];
  return directives.map(([name, sources]) => `${name} ${sources.join(" ")}`).join("; ");
}

/** `CSP_REPORT_ONLY=1|true|yes|on` (runtime): send the policy as report-only; violations show in the browser console. */
export function isReportOnly(value: string | undefined): boolean {
  return ["1", "true", "yes", "on"].includes((value ?? "").trim().toLowerCase());
}

export function cspHeaderName(reportOnly: boolean): string {
  return reportOnly ? "Content-Security-Policy-Report-Only" : "Content-Security-Policy";
}

/** 128 random bits, base64: no character Next's nonce check rejects. */
export function generateNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let binary = "";
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary);
}
