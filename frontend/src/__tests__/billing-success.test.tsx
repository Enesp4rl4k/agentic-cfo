/**
 * /billing/success tells what the company's own subscription record says, never what the address says: anyone can type
 * `?plan=pro`, and no payment provider is open.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ apiClient: { get, post: vi.fn() }, API_MESSAGES: {} }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next-auth/react", () => ({ useSession: () => ({ status: "authenticated", data: { user: {} } }) }));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("plan=pro") }));

import BillingSuccessPage from "@/app/(dashboard)/billing/success/page";

function answer(sub: Record<string, unknown> | "fails") {
  get.mockImplementation(async (...args: unknown[]) => {
    if (args[0] === "/billing/subscription") {
      if (sub === "fails") throw new Error("down");
      return { data: { data: sub } };
    }
    return { data: { data: null } };
  });
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{<BillingSuccessPage />}</QueryClientProvider>);
}

beforeEach(() => get.mockReset());

describe("/billing/success?plan=pro", () => {
  it("does not claim a payment for a company on the free plan, and never names a payment provider", async () => {
    answer({ plan: "free", plan_name: "Ücretsiz", status: "inactive", checkout_available: false });
    renderPage();
    await screen.findByTestId("billing-success");
    expect(screen.getByRole("heading").textContent).toBe("Tamamlanmış bir ödeme görünmüyor");
    expect(document.body.textContent).toMatch(/planı Ücretsiz/);
    expect(document.body.textContent).not.toMatch(/Stripe|etkinleştirildi|ödemeniz tamamlandı|\bpro\b/i);
    expect(screen.getByRole("link", { name: "Faturalamaya dön" }).getAttribute("href")).toBe("/billing");
  });

  it("says the same for a pilot company", async () => {
    answer({ plan: "pilot", plan_name: "Pilot", status: "active", checkout_available: false });
    renderPage();
    await screen.findByTestId("billing-success");
    expect(screen.getByRole("heading").textContent).toBe("Tamamlanmış bir ödeme görünmüyor");
  });

  it("reads the plan from the record when the company really is on a paid plan", async () => {
    answer({ plan: "pro", plan_name: "Pro", status: "active", checkout_available: true });
    renderPage();
    await screen.findByTestId("billing-success");
    expect(screen.getByRole("heading").textContent).toBe("Planınız: Pro");
    expect(document.body.textContent).not.toMatch(/Stripe/);
  });

  it("says it could not read the status, and claims nothing, when the record cannot be read", async () => {
    answer("fails");
    renderPage();
    await screen.findByText("Abonelik durumu okunamadı");
    expect(document.body.textContent).not.toMatch(/ödemeniz tamamlandı|etkinleştirildi/);
  });
});
