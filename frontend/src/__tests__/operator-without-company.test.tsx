import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook } from "@testing-library/react";

let pathname: string | null = "/pilot";
let orgId: string | null = null;

vi.mock("next/navigation", () => ({ usePathname: () => pathname }));
vi.mock("next-auth/react", () => ({
  useSession: () => ({ data: { user: { orgId } }, status: "authenticated" }),
}));

import { useOperatorWithoutCompany } from "@/hooks/useOperatorWithoutCompany";

describe("useOperatorWithoutCompany", () => {
  beforeEach(() => {
    pathname = "/pilot";
    orgId = null;
  });

  it("is true on the operator page for a session with no company", () => {
    expect(renderHook(() => useOperatorWithoutCompany()).result.current).toBe(true);
  });

  it("is false once the session has a company, even on the operator page", () => {
    orgId = "org-1";
    expect(renderHook(() => useOperatorWithoutCompany()).result.current).toBe(false);
  });

  it("is false on every other page, so a company-less user elsewhere keeps the normal behaviour", () => {
    for (const p of ["/baslangic", "/nakit-radari", "/settings/workspace", null]) {
      pathname = p;
      expect(renderHook(() => useOperatorWithoutCompany()).result.current).toBe(false);
    }
  });
});
