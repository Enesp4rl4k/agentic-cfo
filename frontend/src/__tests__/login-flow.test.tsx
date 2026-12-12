/**
 * The way into the product: the session-expired notice, where sign-in leads (only to a path on this site),
 * what the page says when the backend answers "too many tries" or is down, and where APP_HOME sends a company.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { signIn } from "next-auth/react";

const push = vi.fn();
const replace = vi.fn();
let query = new URLSearchParams();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace, refresh: vi.fn() }),
  useSearchParams: () => query,
}));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "o", name: "Org", locale: "tr-TR", base_currency: "TRY" },
    loading: false, error: null, refresh: () => {}, hasTrPack: true, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/components/demo/GuestDemoButton", () => ({ GuestDemoButton: () => null }));
const baslangicDurumu = vi.fn();
vi.mock("@/lib/api/baslangic", () => ({ baslangicDurumu: () => baslangicDurumu() }));

import LoginPage from "@/app/auth/login/page";
import AnaEkranPage from "@/app/(dashboard)/ana-ekran/page";
import { APP_HOME, homeAfterSignIn } from "@/lib/routes";

async function signInWith(result: { error?: string } | undefined) {
  vi.mocked(signIn).mockResolvedValue(result as never);
  const user = userEvent.setup();
  render(<LoginPage />);
  await user.type(screen.getByLabelText("E-posta"), "ada@example.com");
  await user.type(screen.getByLabelText("Şifre"), "StrongPassword123!");
  await user.click(screen.getByRole("button", { name: "Giriş Yap" }));
}

beforeEach(() => {
  vi.clearAllMocks();
  query = new URLSearchParams();
});

describe("session expiry", () => {
  it("explains why the person is on the login page", () => {
    query = new URLSearchParams("reason=session_expired");
    render(<LoginPage />);
    expect(screen.getByTestId("session-expired-notice")).toHaveTextContent(
      "Oturumunuzun süresi doldu. Devam etmek için yeniden giriş yapın.",
    );
  });

  it("says nothing on an ordinary visit", () => {
    render(<LoginPage />);
    expect(screen.queryByTestId("session-expired-notice")).toBeNull();
  });

  it("takes the person back to the page they were on", async () => {
    query = new URLSearchParams("reason=session_expired&callbackUrl=%2Fnakit-radari%3Fjob%3D7");
    await signInWith({});
    await waitFor(() => expect(push).toHaveBeenCalledWith("/nakit-radari?job=7"));
  });
});

describe("where sign-in leads", () => {
  it.each(["//evil.example", "https://evil.example/x", "javascript:alert(1)", "/\\evil.example"])(
    "never follows %s",
    async (bad) => {
      query = new URLSearchParams({ callbackUrl: bad });
      await signInWith({});
      await waitFor(() => expect(push).toHaveBeenCalledWith(APP_HOME));
    },
  );

  it("goes to APP_HOME when nothing was asked for", async () => {
    await signInWith({});
    await waitFor(() => expect(push).toHaveBeenCalledWith(APP_HOME));
  });
});

describe("what the page says when sign-in fails", () => {
  it("names the limit, with the wait the server asked for, and not the password", async () => {
    await signInWith({ error: "rate_limited:45" });
    expect(await screen.findByRole("alert")).toHaveTextContent("Çok fazla deneme yapıldı. Lütfen 45 saniye sonra tekrar deneyin.");
    expect(screen.queryByText(/E-posta veya şifre hatalı/)).toBeNull();
  });

  it("asks for a minute when the server did not say", async () => {
    await signInWith({ error: "rate_limited" });
    expect(await screen.findByRole("alert")).toHaveTextContent("Çok fazla deneme yapıldı. Lütfen bir dakika sonra tekrar deneyin.");
  });

  it("says the sign-in is unavailable when the backend is down", async () => {
    await signInWith({ error: "login_unavailable" });
    expect(await screen.findByRole("alert")).toHaveTextContent("Şu anda giriş yapılamıyor, biraz sonra tekrar deneyin.");
  });

  it("keeps one generic answer for a wrong password", async () => {
    await signInWith({ error: "CredentialsSignin" });
    expect(await screen.findByRole("alert")).toHaveTextContent("E-posta veya şifre hatalı.");
  });
});

describe("APP_HOME", () => {
  it("is the resolver, not a content page", () => {
    expect(APP_HOME).toBe("/ana-ekran");
  });

  it("sends a company with no finished analysis to the first steps and any other to the radar", () => {
    expect(homeAfterSignIn(0)).toBe("/baslangic");
    expect(homeAfterSignIn(3)).toBe("/nakit-radari");
    expect(homeAfterSignIn(null)).toBe("/nakit-radari");
  });

  it.each([
    [{ tamamlanan_analiz: 0 }, "/baslangic"],
    [{ tamamlanan_analiz: 2 }, "/nakit-radari"],
  ])("the page reads the first-steps answer %j and goes to %s", async (answer, to) => {
    baslangicDurumu.mockResolvedValue(answer);
    render(<AnaEkranPage />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith(to));
  });

  it("opens the radar when the answer cannot be read", async () => {
    baslangicDurumu.mockRejectedValue(new Error("down"));
    render(<AnaEkranPage />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/nakit-radari"));
  });
});
