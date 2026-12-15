/**
 * /onay when the server refuses the queues (403). A refused route is an answer, not a hiccup:
 *   - a read-only member (viewer) is told so in the standard sentence and the page asks for no queue at all;
 *   - any other role whose queues come back 403 asks for each of them ONCE (the page used to unmount and mount its
 *     sections in a loop, each remount asking again: hundreds of 403s in seconds, and a console full of them).
 */
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useSession } from "next-auth/react";

import { apiClient } from "@/lib/api/client";
import { shouldRetryQuery } from "@/lib/query-retry";
import { VIEWER_READ_ROUTES } from "@/lib/viewer-routes";

vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import OnayPage from "@/app/(dashboard)/onay/page";

let seen: string[] = [];
const realAdapter = apiClient.defaults.adapter;

function asRole(role: string) {
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u1", email: "a@b.c", role, orgId: "org1" }, accessToken: "tok" },
    status: "authenticated",
  } as never);
}

beforeEach(() => {
  seen = [];
  apiClient.defaults.adapter = async (config) => {
    const path = new URL(`${String(config.baseURL).replace(/\/$/, "")}/${String(config.url).replace(/^\//, "")}`).pathname;
    seen.push(path);
    throw Object.assign(new Error("forbidden"), { response: { status: 403, data: {} }, config });
  };
});
afterEach(() => {
  apiClient.defaults.adapter = realAdapter;
});

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: shouldRetryQuery, retryDelay: 0 } } });
  return render(<QueryClientProvider client={client}><OnayPage /></QueryClientProvider>);
}
const counts = () => seen.reduce<Record<string, number>>((m, p) => ({ ...m, [p]: (m[p] ?? 0) + 1 }), {});

describe("/onay with refused queues", () => {
  it("a viewer is told they have no permission, in the standard sentence, and nothing is requested", async () => {
    asRole("viewer");
    mount();
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain("Onay bekleyenler");
    await new Promise((r) => setTimeout(r, 400));
    // Only what the viewer is admitted to (the company's own settings), never a queue.
    expect(seen.filter((p) => !VIEWER_READ_ROUTES.includes(p))).toEqual([]);
  });

  it("another role whose queues answer 403 asks for each queue once, not in a loop", async () => {
    asRole("analyst");
    mount();
    await waitFor(() => expect(Object.keys(counts()).length).toBeGreaterThan(0));
    await new Promise((r) => setTimeout(r, 600)); // the old loop made dozens of requests in this time
    const per = counts();
    delete per["/api/v1/org/me"]; // the company settings hook is read by two components; not a queue
    for (const path of Object.keys(per)) expect(per[path], `${path}: ${JSON.stringify(per)}`).toBe(1);
    for (const queue of ["/api/v1/analyses/held", "/api/v1/agent-jobs/review-queue", "/api/v1/held-rows/account-questions"]) {
      expect(per[queue], queue).toBe(1);
    }
  });
});
