import { describe, it, expect } from "vitest";
import { safeCallbackPath, sessionExpiredLoginUrl } from "@/lib/safeCallback";
import { loginErrorMessage, loginFailureCode } from "@/lib/loginErrors";
import { proxyClientIp } from "@/lib/loginClientIp";

describe("safeCallbackPath", () => {
  it.each(["/nakit-radari", "/transactions?job=1&x=2", "/a/b#c"])("keeps the path %s", (p) => {
    expect(safeCallbackPath(p, "/home")).toBe(p);
  });

  it.each([
    "//evil.example", "///evil.example", "https://evil.example", "http://evil.example/x", "javascript:alert(1)",
    "evil.example", "/\\evil.example", "/ok\nSet-Cookie: x", "", "/auth/login", "/auth/login?reason=session_expired",
  ])("falls back for %j", (p) => {
    expect(safeCallbackPath(p, "/home")).toBe("/home");
  });

  it("falls back when nothing was asked for", () => {
    expect(safeCallbackPath(null, "/home")).toBe("/home");
    expect(safeCallbackPath(undefined, "/home")).toBe("/home");
  });

  it("reduces an absolute link to this site to its path, and refuses another site's", () => {
    expect(safeCallbackPath("http://localhost:3000/nakit-radari?x=1", "/home", "http://localhost:3000")).toBe("/nakit-radari?x=1");
    expect(safeCallbackPath("http://localhost:3000.evil.example/x", "/home", "http://localhost:3000")).toBe("/home");
    expect(safeCallbackPath("http://evil.example/x", "/home", "http://localhost:3000")).toBe("/home");
  });
});

describe("sessionExpiredLoginUrl", () => {
  it("carries the page the person was on", () => {
    expect(sessionExpiredLoginUrl({ pathname: "/nakit-radari", search: "?job=7" })).toBe(
      "/auth/login?reason=session_expired&callbackUrl=%2Fnakit-radari%3Fjob%3D7",
    );
  });

  it("carries nothing from an auth page", () => {
    expect(sessionExpiredLoginUrl({ pathname: "/auth/login", search: "" })).toBe("/auth/login?reason=session_expired");
    expect(sessionExpiredLoginUrl({ pathname: "/auth/accept-invite", search: "?token=x" })).toBe("/auth/login?reason=session_expired");
  });
});

describe("loginErrors", () => {
  it("maps 429 and 5xx, and nothing else", () => {
    expect(loginFailureCode(429, "45")).toBe("rate_limited:45");
    expect(loginFailureCode(429, null)).toBe("rate_limited");
    expect(loginFailureCode(429, "abc")).toBe("rate_limited");
    expect(loginFailureCode(503, null)).toBe("login_unavailable");
    expect(loginFailureCode(401, "30")).toBeNull();
    expect(loginFailureCode(403, null)).toBeNull();
  });

  it("words a wait of a minute or more in minutes", () => {
    expect(loginErrorMessage("rate_limited:120")).toContain("2 dakika sonra");
    expect(loginErrorMessage("rate_limited:61")).toContain("2 dakika sonra");
  });
});

describe("proxyClientIp", () => {
  it("reads the last entry only, and only when it is an address", () => {
    expect(proxyClientIp({ "x-forwarded-for": "1.1.1.1, 198.51.100.7" })).toBe("198.51.100.7");
    expect(proxyClientIp({ "x-forwarded-for": "2001:db8::1" })).toBe("2001:db8::1");
    expect(proxyClientIp({ "x-forwarded-for": "1.1.1.1, nonsense" })).toBeNull();
    expect(proxyClientIp({ "x-forwarded-for": ["1.1.1.1", "198.51.100.7"] })).toBe("198.51.100.7");
    expect(proxyClientIp({})).toBeNull();
    expect(proxyClientIp(undefined)).toBeNull();
  });
});
