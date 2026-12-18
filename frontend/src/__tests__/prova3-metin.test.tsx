/** Third pilot rehearsal, dead buttons and strangers' names: only what works is drawn, and the placeholders name no one. */
import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/auth/login",
}));
vi.mock("next-auth/react", () => ({ signIn: vi.fn(), useSession: () => ({ data: null, status: "unauthenticated" }) }));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({ org: null, loading: false, error: null, refresh: () => {}, hasTrPack: true, baseCurrency: "TRY", locale: "tr-TR" }),
}));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/components/demo/GuestDemoButton", () => ({
  GuestDemoButton: ({ children }: { children: React.ReactNode }) => <button type="button">{children}</button>,
}));

import LoginPage from "@/app/auth/login/page";
import RegisterPage from "@/app/auth/register/page";

const reply = (body: unknown) => ({ ok: true, status: 200, json: async () => body });
function server(providers: string[]) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) =>
    String(url).endsWith("/auth/sso/providers") ? reply({ data: { providers } }) : reply({ data: { open: true } })));
}

beforeEach(() => vi.unstubAllEnvs());
afterEach(() => vi.unstubAllEnvs());

describe("the sign-in page", () => {
  it("draws no Microsoft or Google button when the server has set none up", async () => {
    server([]);
    render(<LoginPage />);
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: /Microsoft|Google/ })).toBeNull();
    expect(screen.queryByText("veya e-posta ile")).toBeNull();
  });

  it("draws only the provider the server has set up", async () => {
    server(["google"]);
    render(<LoginPage />);
    expect(await screen.findByRole("button", { name: /Google/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Microsoft/ })).toBeNull();
  });

  it("draws no demo button unless the demo is switched on", async () => {
    server([]);
    const { unmount } = render(<LoginPage />);
    expect(screen.queryByRole("button", { name: /demoyu dene/i })).toBeNull();
    unmount();
    vi.stubEnv("NEXT_PUBLIC_DEMO_MODE", "true");
    render(<LoginPage />);
    expect(screen.getByRole("button", { name: /demoyu dene/i })).toBeInTheDocument();
  });
});

describe("the sign-up page", () => {
  it("shows neutral placeholders and says 'şirket', never a stranger's name or 'workspace'", async () => {
    server([]);
    render(<RegisterPage />);
    const ad = await screen.findByLabelText("Ad Soyad");
    expect(ad).toHaveAttribute("placeholder", "Adınız ve soyadınız");
    fireEvent.change(ad, { target: { value: "Test Kişi" } });
    fireEvent.change(screen.getByLabelText("E-posta"), { target: { value: "test@ornek.test" } });
    fireEvent.change(screen.getByLabelText("Şifre"), { target: { value: "uzun-bir-sifre-1" } });
    fireEvent.click(screen.getByRole("button", { name: /Devam Et/ }));
    const sirket = await screen.findByLabelText("Şirket adı");
    expect(sirket).toHaveAttribute("placeholder", "Şirketinizin adı");
    expect(screen.getByText("Ekibiniz bu şirket altında çalışacak.")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/Ahmet|Acme|workspace/i);
  });
});
