/**
 * The Content-Security-Policy builder (src/lib/csp.ts) and the header the middleware puts on a response.
 */
// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { encode } from "next-auth/jwt";
import { apiConnectSources, buildCsp, cspHeaderName, generateNonce, isReportOnly } from "@/lib/csp";
import middleware, { config } from "@/middleware";

const NONCE = "dGVzdC1ub25jZS0xMjM0NQ==";

function directive(csp: string, name: string): string[] {
  const found = csp.split("; ").find((d) => d.startsWith(`${name} `));
  expect(found, `${name} missing from ${csp}`).toBeDefined();
  return found!.split(" ").slice(1);
}

describe("buildCsp", () => {
  const prod = buildCsp({ nonce: NONCE, apiUrl: "https://api.example.com" });

  it("carries the nonce with strict-dynamic and no inline or eval script in production", () => {
    const script = directive(prod, "script-src");
    expect(script).toContain(`'nonce-${NONCE}'`);
    expect(script).toContain("'strict-dynamic'");
    expect(script).not.toContain("'unsafe-inline'");
    expect(script).not.toContain("'unsafe-eval'");
    expect(prod).not.toContain("unsafe-eval");
  });

  it("allows eval only in development", () => {
    const dev = buildCsp({ nonce: NONCE, apiUrl: "http://localhost:8000", isDev: true });
    expect(directive(dev, "script-src")).toContain("'unsafe-eval'");
    expect(directive(dev, "script-src")).not.toContain("'unsafe-inline'");
  });

  it("allows the API origin over http(s) and ws(s), and nothing else, in connect-src", () => {
    expect(directive(prod, "connect-src")).toEqual(["'self'", "https://api.example.com", "wss://api.example.com"]);
    const local = buildCsp({ nonce: NONCE, apiUrl: "http://localhost:8001/" });
    expect(directive(local, "connect-src")).toEqual(["'self'", "http://localhost:8001", "ws://localhost:8001"]);
  });

  it("keeps the port and drops a path of the API URL", () => {
    expect(apiConnectSources("https://api.example.com:8443/api/v1")).toEqual([
      "https://api.example.com:8443",
      "wss://api.example.com:8443",
    ]);
  });

  it("adds no origin for a missing, malformed or non-http API URL", () => {
    for (const bad of [undefined, "", "not a url", "javascript:alert(1)", "ftp://x.example"]) {
      expect(apiConnectSources(bad)).toEqual([]);
      expect(directive(buildCsp({ nonce: NONCE, apiUrl: bad }), "connect-src")).toEqual(["'self'"]);
    }
  });

  it("has no wildcard source anywhere", () => {
    for (const csp of [prod, buildCsp({ nonce: NONCE, isDev: true })]) {
      expect(csp.split(/[\s;]+/).filter((token) => token.includes("*"))).toEqual([]);
    }
  });

  it("locks framing, base, forms and plugins", () => {
    expect(directive(prod, "default-src")).toEqual(["'self'"]);
    expect(directive(prod, "frame-ancestors")).toEqual(["'none'"]);
    expect(directive(prod, "base-uri")).toEqual(["'self'"]);
    expect(directive(prod, "form-action")).toEqual(["'self'"]);
    expect(directive(prod, "object-src")).toEqual(["'none'"]);
    expect(directive(prod, "img-src")).toEqual(["'self'", "data:"]);
  });
});

describe("report-only switch", () => {
  it("enforces unless CSP_REPORT_ONLY says otherwise", () => {
    expect(isReportOnly(undefined)).toBe(false);
    expect(isReportOnly("")).toBe(false);
    expect(isReportOnly("false")).toBe(false);
    expect(isReportOnly("0")).toBe(false);
    // The compose files pass an empty string when the operator sets nothing: that must enforce.
    expect(isReportOnly("   ")).toBe(false);
    for (const on of ["1", "true", "TRUE", " yes ", "on"]) expect(isReportOnly(on)).toBe(true);
    expect(cspHeaderName(false)).toBe("Content-Security-Policy");
    expect(cspHeaderName(true)).toBe("Content-Security-Policy-Report-Only");
  });
});

describe("generateNonce", () => {
  it("is base64, long enough and different each time", () => {
    const a = generateNonce();
    expect(a).toMatch(/^[A-Za-z0-9+/]+=*$/);
    expect(a.length).toBeGreaterThanOrEqual(22);
    expect(generateNonce()).not.toBe(a);
  });
});

describe("middleware response", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("sets an enforcing CSP on a public page, with a nonce per request", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.example.com");
    vi.stubEnv("CSP_REPORT_ONLY", "");
    const call = () => middleware(new NextRequest("https://app.example.com/auth/login"), {} as never) as Response;
    const first = await call();
    const csp = first.headers.get("content-security-policy");
    expect(csp).toContain("connect-src 'self' https://api.example.com wss://api.example.com");
    expect(first.headers.get("content-security-policy-report-only")).toBeNull();
    const nonce = /'nonce-([^']+)'/.exec(csp ?? "")?.[1];
    expect(nonce).toBeTruthy();
    const second = (await call()).headers.get("content-security-policy");
    expect(second).not.toContain(`'nonce-${nonce}'`);
  });

  it("sends report-only instead when CSP_REPORT_ONLY is on", async () => {
    vi.stubEnv("CSP_REPORT_ONLY", "true");
    const res = (await middleware(new NextRequest("https://app.example.com/"), {} as never)) as Response;
    expect(res.headers.get("content-security-policy-report-only")).toContain("script-src");
    expect(res.headers.get("content-security-policy")).toBeNull();
  });

  it("runs on pages and API routes, not on build assets", () => {
    const re = new RegExp(`^${config.matcher[0]}$`);
    for (const p of ["/", "/auth/login", "/pnl", "/api/health"]) expect(re.test(p)).toBe(true);
    for (const p of ["/_next/static/chunks/a.js", "/_next/image", "/favicon.ico"]) expect(re.test(p)).toBe(false);
  });
});

describe("middleware dispatch to the auth guard", () => {
  const SECRET = "csp-test-throwaway-secret-0123456789abcdef";
  const call = (url: string, headers?: Record<string, string>) =>
    middleware(new NextRequest(url, { headers }), {} as never) as Promise<Response> | Response;

  afterEach(() => vi.unstubAllEnvs());

  it.each(["/pnl", "/cfo"])("sends an unauthenticated visitor of %s to the login page", async (path) => {
    vi.stubEnv("NEXTAUTH_SECRET", SECRET);
    const res = await call(`https://app.example.com${path}`);
    expect(res.status).toBeGreaterThanOrEqual(300);
    expect(res.status).toBeLessThan(400);
    const location = new URL(res.headers.get("location") ?? "", "https://app.example.com");
    expect(location.pathname).toBe("/auth/login");
  });

  it.each(["/api/health", "/auth/login", "/"])("serves public %s with the CSP and no redirect", async (path) => {
    vi.stubEnv("NEXTAUTH_SECRET", SECRET);
    const res = await call(`https://app.example.com${path}`);
    expect(res.headers.get("location")).toBeNull();
    expect(res.headers.get("content-security-policy")).toContain("script-src");
  });

  it("lets a signed-in session through a protected path, with the CSP", async () => {
    vi.stubEnv("NEXTAUTH_SECRET", SECRET);
    const token = await encode({ token: { sub: "u1", role: "cfo", userId: "u1", orgId: "o1", accessToken: "a", refreshToken: "r" }, secret: SECRET });
    const res = await call("https://app.example.com/pnl", {
      cookie: `next-auth.session-token=${token}`,
    });
    expect(res.headers.get("location")).toBeNull();
    expect(res.headers.get("content-security-policy")).toContain("'strict-dynamic'");
  });
});
