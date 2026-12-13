/** The sign-up page promises nothing the pilot does not have: no free trial, no card talk, no agent count. */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "o", name: "Org", locale: "tr-TR", base_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, hasTrPack: true, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import RegisterPage from "@/app/auth/register/page";

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ data: { open: true } }) }));
});

describe("/auth/register", () => {
  it("says nothing about a free trial, a credit card or a number of agents", async () => {
    render(<RegisterPage />);
    await screen.findByRole("heading", { name: "Hesap Oluştur" });
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/14 gün|ücretsiz|kredi kartı|AI ajan|ajan paralel|C-Suite/i);
  });
});
