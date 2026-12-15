import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook } from "@testing-library/react";

let pathname: string | null = "/baslangic";
let orgId: string | null = null;

vi.mock("next/navigation", () => ({ usePathname: () => pathname }));
vi.mock("next-auth/react", () => ({
  useSession: () => ({ data: { user: { orgId } }, status: "authenticated" }),
}));

import { useNoCompanyYet } from "@/hooks/useNoCompanyYet";

describe("useNoCompanyYet", () => {
  beforeEach(() => {
    pathname = "/baslangic";
    orgId = null;
  });

  it("is true on the setup page for a session with no company", () => {
    expect(renderHook(() => useNoCompanyYet()).result.current).toBe(true);
  });

  it("is true on the entry screen that sends a new account on to the setup page", () => {
    pathname = "/ana-ekran";
    expect(renderHook(() => useNoCompanyYet()).result.current).toBe(true);
  });

  it("is false once the session carries the company", () => {
    orgId = "org-1";
    expect(renderHook(() => useNoCompanyYet()).result.current).toBe(false);
  });

  it("is false everywhere else, so no other page stops asking", () => {
    for (const p of ["/nakit-radari", "/settings/workspace", "/bu-hafta", null]) {
      pathname = p;
      expect(renderHook(() => useNoCompanyYet()).result.current).toBe(false);
    }
  });

  it("is still true on the operator page without a company", () => {
    pathname = "/pilot";
    expect(renderHook(() => useNoCompanyYet()).result.current).toBe(true);
  });
});
