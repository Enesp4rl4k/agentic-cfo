/** Sign-up says what was wrong, per field, keeps what was typed (never the password) and carries the company name on. */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }), usePathname: () => "/auth/register" }));
vi.mock("next-auth/react", () => ({ signIn: vi.fn(), useSession: () => ({ data: null, status: "unauthenticated" }) }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({ org: null, loading: false, error: null, refresh: () => {}, hasTrPack: true, baseCurrency: "TRY", locale: "tr-TR" }),
}));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import RegisterPage from "@/app/auth/register/page";
import { registerFailure } from "@/lib/registerErrors";

const reply = (status: number, body: unknown) => ({ ok: status < 400, status, json: async () => body });
let registerAnswer: ReturnType<typeof reply>;
const fetchMock = vi.fn();

beforeEach(() => {
  window.localStorage.clear();
  registerAnswer = reply(201, { data: { accepted: true, verification_required: true } });
  fetchMock.mockReset();
  fetchMock.mockImplementation(async (url: string) =>
    String(url).endsWith("/auth/registration") ? reply(200, { data: { open: true } }) : registerAnswer);
  vi.stubGlobal("fetch", fetchMock);
});

const registerCalls = () => fetchMock.mock.calls.filter(([u]) => String(u).endsWith("/auth/register"));

async function fillAccount(email = "ayse@ornek.test") {
  render(<RegisterPage />);
  fireEvent.change(await screen.findByLabelText("Ad Soyad"), { target: { value: "Ayşe Yılmaz" } });
  fireEvent.change(screen.getByLabelText("E-posta"), { target: { value: email } });
  fireEvent.change(screen.getByLabelText("Şifre"), { target: { value: "uzun-bir-sifre-1" } });
  fireEvent.click(screen.getByRole("button", { name: /Devam Et/ }));
}

async function toWorkspaceAndSubmit(name = "Yıldız Tekstil") {
  fireEvent.change(await screen.findByLabelText("Workspace Adı"), { target: { value: name } });
  fireEvent.click(screen.getByRole("button", { name: /Workspace Oluştur/ }));
}

describe("/auth/register errors", () => {
  it("says an e-mail address that is not one before sending anything, and puts the cursor there", async () => {
    await fillAccount("bozuk-eposta");
    expect(await screen.findByText("E-posta adresi geçerli görünmüyor. Örnek: ad@sirket.com")).toBeInTheDocument();
    expect(screen.getByLabelText("E-posta")).toHaveFocus();
    expect(screen.getByLabelText("E-posta")).toHaveAttribute("aria-invalid", "true");
    expect(registerCalls()).toHaveLength(0);
  });

  it("shows the API's reason on the field, keeps the typed values, clears only the password and focuses the field", async () => {
    registerAnswer = reply(422, {
      data: null, error: "Geçersiz istek parametreleri", status_code: 422,
      details: [{ type: "value_error", loc: ["body", "email"], msg: "value is not a valid email address" }],
    });
    await fillAccount("a@b.co");
    await toWorkspaceAndSubmit();
    expect(await screen.findByText("E-posta adresi geçerli görünmüyor. Örnek: ad@sirket.com")).toBeInTheDocument();
    expect(screen.getByLabelText("Ad Soyad")).toHaveValue("Ayşe Yılmaz");
    expect(screen.getByLabelText("E-posta")).toHaveValue("a@b.co");
    expect(screen.getByLabelText("Şifre")).toHaveValue("");
    await waitFor(() => expect(screen.getByLabelText("E-posta")).toHaveFocus());
    expect(screen.queryByText("Kayıt başarısız.")).toBeNull();
  });

  it("states the password rule when the API says it is too short", async () => {
    registerAnswer = reply(422, { details: [{ type: "string_too_short", loc: ["body", "password"] }] });
    await fillAccount();
    await toWorkspaceAndSubmit();
    expect(await screen.findByText("Şifre en az 8 karakter olmalı.")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText("Şifre")).toHaveFocus());
  });

  it("names a taken address only when the API itself says so", async () => {
    registerAnswer = reply(400, { detail: "Bu e-posta adresi zaten kayıtlı." });
    await fillAccount();
    await toWorkspaceAndSubmit();
    expect(await screen.findByText("Bu e-posta adresiyle zaten bir hesap var. Giriş yapın ya da şifrenizi sıfırlayın.")).toBeInTheDocument();
  });

  it("keeps the company name for the setup page when the address must be verified first", async () => {
    await fillAccount();
    await toWorkspaceAndSubmit("Yıldız Tekstil");
    await screen.findByRole("status");
    expect(window.localStorage.getItem("tiphys.pending-company-name")).toBe("Yıldız Tekstil");
  });
});

describe("registerFailure", () => {
  it("falls back to a general sentence for an answer it cannot place", () => {
    expect(registerFailure(500, null)).toEqual({ fields: {}, general: "general" });
    expect(registerFailure(422, { details: [{ loc: ["body", "x"], type: "t" }] }).general).toBe("general");
  });
});
