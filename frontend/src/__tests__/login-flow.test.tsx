/**
 * The way into the product: the session-expired notice, where sign-in leads (only to a path on this site),
 * what the page says when the backend answers "too many tries" or is down, and where APP_HOME sends a company.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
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
import AnaEkranPage from "@/app/ana-ekran/page";
import { APP_HOME, HOME_DECISION_MS, homeAfterSignIn } from "@/lib/routes";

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
      "Oturumunuzun süresi doldu. Devam etmek için yeniden giriş yapın; girişten sonra aynı sayfaya dönersiniz. Kaydedilmemiş bilgileri (seçtiğiniz dosya, doldurduğunuz form) yeniden girmeniz gerekir.",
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

  it("sends a company with no finished analysis to the first steps and any other to the week", () => {
    expect(homeAfterSignIn(0)).toBe("/baslangic");
    expect(homeAfterSignIn(3)).toBe("/bu-hafta");
    expect(homeAfterSignIn(null)).toBe("/bu-hafta");
    // A read-only member (an invited accountant) starts on the week, never on the first-steps guide.
    expect(homeAfterSignIn(0, "viewer")).toBe("/bu-hafta");
    expect(homeAfterSignIn(3, "viewer")).toBe("/bu-hafta");
    expect(homeAfterSignIn(0, "owner")).toBe("/baslangic");
  });

  it.each([
    [{ tamamlanan_analiz: 0 }, "/baslangic"],
    [{ tamamlanan_analiz: 2 }, "/bu-hafta"],
  ])("the page reads the first-steps answer %j and goes to %s", async (answer, to) => {
    baslangicDurumu.mockResolvedValue(answer);
    render(<AnaEkranPage />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith(to));
  });

  it.each([
    ["403 (a role that may not read it)", Object.assign(new Error("Forbidden"), { status: 403 })],
    ["404", Object.assign(new Error("Not found"), { status: 404 })],
    ["500", Object.assign(new Error("Server"), { status: 500 })],
    ["a network error", new Error("Network Error")],
  ])("opens the week on %s", async (_name, failure) => {
    baslangicDurumu.mockRejectedValue(failure);
    render(<AnaEkranPage />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/bu-hafta"));
  });

  it("opens the week when the answer never comes, and offers the link meanwhile", async () => {
    vi.useFakeTimers();
    try {
      baslangicDurumu.mockReturnValue(new Promise(() => {}));
      render(<AnaEkranPage />);
      await act(async () => { await vi.advanceTimersByTimeAsync(2100); });
      expect(screen.getByRole("link", { name: "Devam et" })).toHaveAttribute("href", "/bu-hafta");
      expect(replace).not.toHaveBeenCalled();
      await act(async () => { await vi.advanceTimersByTimeAsync(HOME_DECISION_MS); });
      expect(replace).toHaveBeenCalledTimes(1);
      expect(replace).toHaveBeenCalledWith("/bu-hafta");
    } finally {
      vi.useRealTimers();
    }
  });

  it("decides once: a late answer after the deadline changes nothing", async () => {
    vi.useFakeTimers();
    try {
      let answer: (v: unknown) => void = () => {};
      baslangicDurumu.mockReturnValue(new Promise((r) => { answer = r; }));
      render(<AnaEkranPage />);
      await act(async () => { await vi.advanceTimersByTimeAsync(HOME_DECISION_MS + 100); });
      expect(replace).toHaveBeenCalledWith("/bu-hafta");
      answer({ tamamlanan_analiz: 0 });
      await act(async () => { await vi.advanceTimersByTimeAsync(10); });
      expect(replace).toHaveBeenCalledTimes(1);
      expect(replace).toHaveBeenCalledWith("/bu-hafta");
    } finally {
      vi.useRealTimers();
    }
  });

  it("is not behind the dashboard layout's notice gate", async () => {
    const { readFileSync, existsSync } = await import("node:fs");
    expect(existsSync("src/app/ana-ekran/page.tsx")).toBe(true);
    expect(existsSync("src/app/(dashboard)/ana-ekran")).toBe(false);
    expect(readFileSync("src/app/(dashboard)/layout.tsx", "utf-8")).toContain("NoticeGate");
  });
});
