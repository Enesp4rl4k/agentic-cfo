/** Prova 11 bulgu 5: a signed-in person who opens the bare address lands on their home, not on the marketing page. */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";

const getToken = vi.fn();
const redirect = vi.fn((to: string) => {
  throw new Error(`NEXT_REDIRECT:${to}`);
});
vi.mock("next-auth/jwt", () => ({ getToken: (...a: unknown[]) => getToken(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirect(to) }));
vi.mock("next/headers", () => ({
  cookies: async () => ({ getAll: () => [{ name: "next-auth.session-token", value: "abc" }] }),
}));
vi.mock("@/components/brand-landing/BrandLanding", () => ({ BrandLanding: () => <p>Tanıtım sayfası</p> }));
vi.mock("@/components/brand-landing/locale", () => ({ resolveLandingLocale: async () => "tr" }));

import LandingPage from "@/app/(landing)/page";

describe("the bare address", () => {
  beforeEach(() => {
    getToken.mockReset();
    redirect.mockClear();
  });

  it("sends a signed-in person to their home", async () => {
    getToken.mockResolvedValue({ sub: "u1", role: "owner" });
    await expect(LandingPage()).rejects.toThrow("NEXT_REDIRECT:/ana-ekran");
    expect(getToken.mock.calls[0][0].req.cookies["next-auth.session-token"]).toBe("abc");
  });

  it("shows the marketing page to a visitor", async () => {
    getToken.mockResolvedValue(null);
    const page = await LandingPage();
    expect(redirect).not.toHaveBeenCalled();
    expect((page as React.ReactElement).type).toBeTruthy();
  });
});
