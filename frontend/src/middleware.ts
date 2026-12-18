/**
 * Next.js middleware — authentication + role-based authorization.
 *
 * Auth guard (unauthenticated → /auth/login):
 *   Everything under /dashboard, /upload, /pnl, etc.
 *
 * Role guard (insufficient role → ACCESS_DENIED_ROUTE):
 *   Certain routes require a role class (contributor / writer / decider /
 *   billing, see @/lib/roles). Viewers cannot reach any of them; analysts only
 *   the contributor pages (upload).
 *
 * Public routes (no auth):
 *   /               (landing page)
 *   /api/health     (container health check, smoke test, uptime monitor)
 *   /pricing
 *   /auth/*         (login, register)
 *   /api/auth/*     (NextAuth endpoints)
 *   /_next/*
 *   /favicon.ico
 *
 * Roles are classes, not a ladder: cfo and smmm are writers, not deciders.
 */

import { withAuth, type NextRequestWithAuth } from "next-auth/middleware";
import { NextResponse, type NextFetchEvent, type NextRequest } from "next/server";
import { buildCsp, cspHeaderName, generateNonce, isReportOnly } from "@/lib/csp";
import { ACCESS_DENIED_ROUTE, WEEK_ROUTE } from "@/lib/routes";
import { ROUTE_RULES, hasRoleClass } from "@/lib/roles";

// Roles and the page → class map live in @/lib/roles, mirrored from the backend.

// ── Content-Security-Policy ────────────────────────────────────────────────────

/**
 * Continue the request with a fresh nonce. The policy goes on the request (Next reads the nonce from it
 * and stamps its own scripts; the layout reads `x-nonce`) and on the response (the browser enforces it).
 */
function nextWithCsp(req: NextRequest): NextResponse {
  const nonce = generateNonce();
  const csp = buildCsp({
    nonce,
    apiUrl: process.env.NEXT_PUBLIC_API_URL,
    isDev: process.env.NODE_ENV === "development",
  });
  const headerName = cspHeaderName(isReportOnly(process.env.CSP_REPORT_ONLY));

  const requestHeaders = new Headers(req.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set(headerName, csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set(headerName, csp);
  return response;
}

// ── Middleware ─────────────────────────────────────────────────────────────────

const authMiddleware = withAuth(
  function middleware(req: NextRequestWithAuth) {
    const { pathname } = req.nextUrl;
    const token = req.nextauth.token;
    const role  = (token?.role as string) ?? "viewer";

    // Find the first matching role rule
    const rule = ROUTE_RULES.find((r) => pathname.startsWith(r.prefix));

    if (rule && !hasRoleClass(role, rule.cls)) {
      // `(dashboard)` is a route group, not a URL segment: there is no
      // /dashboard page, so every denial used to land on Next's 404 with
      // an informative query param attached to nothing.
      const redirectUrl = req.nextUrl.clone();
      // A read-only member goes straight to the week (the home screen would only send them there after a request they cannot make).
      redirectUrl.pathname = role === "viewer" ? WEEK_ROUTE : ACCESS_DENIED_ROUTE;
      redirectUrl.searchParams.set("unauthorized", "1");
      redirectUrl.searchParams.set("required", rule.cls);
      return NextResponse.redirect(redirectUrl);
    }

    return nextWithCsp(req);
  },
  {
    // The middleware previously used next-auth's default /api/auth/signin as
    // the unauthorized target, so a bounced request made an extra hop through
    // it (which rewrote callbackUrl to an absolute URL) before reaching the
    // custom page. Pointing it at the configured pages lands directly on ours.
    pages: {
      signIn: "/auth/login",
      error: "/auth/login",
    },
    callbacks: {
      // authorized() returning false → redirects to /auth/login automatically
      authorized: ({ token }) => !!token,
    },
  }
);

/**
 * Paths behind the auth guard: everything except the public ones. Previously the whole matcher; now only the
 * guard's own scope, because the CSP has to reach the public pages too (landing, login, pricing).
 * Public: /, /pricing, /auth/*, /api/auth/*, /api/health (the container health check, the smoke test and an
 * uptime monitor must get 200, not a redirect to the login page), /_next/*, /favicon.ico, /icon.svg (the tab icon: behind the guard it answered a redirect to the login page, which the page's img-src refuses)
 */
export const AUTH_PROTECTED_PATTERN =
  "/((?!$|pricing|auth|api/auth|api/health$|_next/static|_next/image|favicon.ico|icon.svg).*)";

export function isAuthProtected(pathname: string): boolean {
  return new RegExp(`^${AUTH_PROTECTED_PATTERN}$`).test(pathname);
}

export default function middleware(req: NextRequest, event: NextFetchEvent) {
  if (isAuthProtected(req.nextUrl.pathname)) {
    return authMiddleware(req as NextRequestWithAuth, event);
  }
  return nextWithCsp(req);
}

export const config = {
  // Every page and route, not the build's static files and the icon (no document there to protect).
  matcher: ["/((?!_next/static|_next/image|favicon.ico|icon.svg).*)"],
};
