/**
 * The plan a company sees: one source (`GET /billing/subscription`, read through `usePlan`), "Pilot" for a pilot
 * company, and no upgrade prompt or price list while no payment provider is configured.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("@/lib/api/client", () => ({
  apiClient: { get, post: vi.fn() },
  API_MESSAGES: { billingLoad: "x", checkoutUrl: "x", checkout: "x", portalUrl: "x", portal: "x" },
}));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next-auth/react", () => ({ useSession: () => ({ status: "authenticated", data: { user: {} } }) }));

import BillingPage from "@/app/(dashboard)/billing/page";
import { usePlan } from "@/hooks/usePlan";

const subscription = (over: Record<string, unknown> = {}) => ({
  plan: "pilot", plan_name: "Pilot", status: "active", limits: { max_uploads_per_month: 100 },
  checkout_available: false, support_contact: null, ...over,
});

function answer(sub: Record<string, unknown>) {
  get.mockImplementation(async (...args: unknown[]) => {
    const url = args[0];
    if (url === "/billing/subscription") return { data: { data: sub } };
    if (url === "/billing/plans") {
      return { data: { data: { plans: [{ id: "pro", name: "Pro", price_monthly_try: 990, price_yearly_try: 9900,
        yearly_savings_pct: 17, max_orgs: 1, max_uploads_per_month: null, max_users: 5, features: ["Hepsi"] }] } } };
    }
    if (url === "/billing/usage") {
      return { data: { data: { resets_on: "1 Ocak 2027", resources: { upload: { used: 3, limit: 3, unlimited: false } } } } };
    }
    return { data: { data: null } }; // anything else the shell asks (e.g. the i18n locale): nothing
  });
}

function renderPage(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

beforeEach(() => get.mockReset());

describe("/billing without a payment provider", () => {
  it("names the plan and who to write to, and sells nothing", async () => {
    answer(subscription({ support_contact: "destek@tiphys.example" }));
    renderPage(<BillingPage />);
    await screen.findByTestId("billing-no-checkout");
    expect(screen.getByRole("heading").textContent).toBe("Planınız: Pilot");
    expect(screen.getByText(/Aylık dosya yükleme hakkı: 100/)).toBeTruthy();
    expect(screen.getByText(/destek@tiphys\.example/)).toBeTruthy();
    expect(screen.queryByText(/Planı seç/)).toBeNull();
    expect(screen.queryByText(/₺|\/mo|Startup/)).toBeNull();
    expect(get).not.toHaveBeenCalledWith("/billing/plans");
  });

  it("names no administrator and no way to buy when no contact is configured", async () => {
    answer(subscription({ plan: "free", plan_name: "Ücretsiz", limits: { max_uploads_per_month: 3 } }));
    renderPage(<BillingPage />);
    await screen.findByTestId("billing-no-checkout");
    expect(screen.getByRole("heading").textContent).toBe("Planınız: Ücretsiz");
    expect(screen.queryByText(/platform yöneticinizle/)).toBeNull(); // no administrator is named: there is none above an owner
    expect(screen.getByText(/plan bu ekrandan değiştirilemez/)).toBeTruthy();
    // a way forward that exists: the person who invited you; no address is made up
    expect(screen.getByText("Planınızı değiştirmek için sizi davet eden kişiyle iletişime geçin.")).toBeTruthy();
    expect((await screen.findByTestId("upload-allowance")).textContent).toBe("Bu ay 3 yüklemenin hepsi kullanıldı; yeni dosya eklenemez. 1 Ocak 2027 tarihinde yenilenir.");
    expect(document.querySelector("a[href^='mailto:']")).toBeNull();
  });

  it("shows a configured contact as a mailto link", async () => {
    answer(subscription({ plan: "free", plan_name: "Ücretsiz", limits: { max_uploads_per_month: 3 }, support_contact: "destek@tiphys.example" }));
    renderPage(<BillingPage />);
    const link = await screen.findByRole("link", { name: "destek@tiphys.example" });
    expect(link.getAttribute("href")).toBe("mailto:destek@tiphys.example");
  });
});

describe("/billing with a payment provider", () => {
  it("still offers the plans, with Turkish period labels", async () => {
    answer(subscription({ plan: "free", plan_name: "Ücretsiz", checkout_available: true }));
    renderPage(<BillingPage />);
    await screen.findByText("Pro");
    expect(screen.getAllByText("Planı seç").length).toBeGreaterThan(0);
    expect(screen.getByText("/ay")).toBeTruthy();
    expect(screen.queryByTestId("billing-no-checkout")).toBeNull();
  });
});

describe("usePlan", () => {
  function Probe() {
    const p = usePlan();
    return <p data-testid="p">{String(p.planName)}|{String(p.checkoutAvailable)}</p>;
  }

  it("reads the one resolver's answer", async () => {
    answer(subscription());
    renderPage(<Probe />);
    await waitFor(() => expect(screen.getByTestId("p").textContent).toBe("Pilot|false"));
  });

  it("claims nothing when the plan cannot be read (no name, no upgrade prompt)", async () => {
    get.mockImplementation(async (...args: unknown[]) => {
      if (args[0] === "/billing/subscription") throw new Error("503");
      return { data: { data: null } };
    });
    renderPage(<Probe />);
    await waitFor(() => expect(get).toHaveBeenCalled());
    expect(screen.getByTestId("p").textContent).toBe("null|false");
  });
});
