/**
 * Which paths the auth middleware leaves public.
 *
 * The guard's pattern is an exclusion pattern: a path it matches is protected (the middleware itself
 * now runs on every page, for the CSP, and sends only these paths through the auth guard).
 * This pins the public surface so a change to the pattern cannot open a page by
 * accident, or close the landing (`/`) and the auth pages to visitors.
 */
import { describe, it, expect } from "vitest";
import { isAuthProtected } from "@/middleware";

const isProtected = isAuthProtected;

describe("auth middleware: public routes", () => {
  it.each(["/", "/pricing", "/auth/login", "/auth/register", "/api/auth/session", "/api/health"])("leaves %s public", (path) => {
    expect(isProtected(path)).toBe(false);
  });

  it.each(["/marka", "/pnl", "/upload", "/settings/workspace", "/pilot", "/nakit-radari", "/baslangic"])(
    "still protects %s",
    (path) => {
      expect(isProtected(path)).toBe(true);
    },
  );
});

describe("the tab icon is public (prova 4)", () => {
  it("is not behind the login guard: a redirect to the login page is not an image", () => {
    expect(isProtected("/icon.svg")).toBe(false);
    expect(isProtected("/pnl")).toBe(true);
  });
});
