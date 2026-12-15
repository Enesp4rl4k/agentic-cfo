/**
 * The role gate (middleware) turns a person away from a page their role may not open and sends them to the week
 * with `?unauthorized=1`. The week says why in one line; arriving any other way shows nothing.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";

let query: Record<string, string> = {};
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => ({ get: (k: string) => query[k] ?? null }),
  usePathname: () => "/bu-hafta",
}));

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { AccessDeniedNotice } from "@/components/ui/access-denied-notice";

beforeEach(() => { query = {}; });

describe("AccessDeniedNotice", () => {
  it("says why the person was sent here, in plain Turkish", () => {
    query = { unauthorized: "1", required: "decider" };
    render(<AccessDeniedNotice />);
    expect(screen.getByRole("status").textContent).toBe("İstediğiniz sayfa rolünüze açık değil; bu yüzden sizi haftalık ekrana yönlendirdik.");
  });

  it("is not drawn for anyone who simply opened the week", () => {
    const { container } = render(<AccessDeniedNotice />);
    expect(container.textContent).toBe("");
  });
});
