/**
 * The menu and the shell lead somewhere that exists for the person who is signed in:
 *  - an entry of "Son analizler" opens that upload's reports (it used to open "/?job=", the landing page that invites
 *    a signed-in owner to sign up),
 *  - the logo and the breadcrumb's first step open the app home, not the landing page,
 *  - a read-only member who types the address of a page the server refuses all requests of is told so, with the way back
 *    to the week, instead of an empty state or a failure that says something untrue about the company.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useSession } from "next-auth/react";

const nav = vi.hoisted(() => ({ pathname: "/reports" }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => ({ get: () => null }),
  usePathname: () => nav.pathname,
}));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("@/components/ui/agent-chat-panel", () => ({ AgentChatPanel: () => null }));
vi.mock("@/hooks/useCFO", () => ({
  useJobs: () => ({
    data: [
      { job_id: "job-2", filename: "ikinci-hesap.csv", status: "completed", created_at: "2026-12-16T08:00:00Z", unreadable: false },
      { job_id: "job-1", filename: "ilk-hesap.csv", status: "completed", created_at: "2026-12-15T08:00:00Z", unreadable: false },
    ],
  }),
  useAnomalies: () => ({ data: undefined }),
}));
vi.mock("@/lib/api/client", () => ({
  apiClient: {
    get: vi.fn(async (url: string) => {
      if (url === "/privacy/notices") return { data: { data: { must_accept: false } } };
      throw Object.assign(new Error("not found"), { status: 404 });
    }),
    post: vi.fn(),
    defaults: {},
  },
}));

import DashboardLayout from "@/app/(dashboard)/layout";
import { APP_HOME, RECENT_ANALYSIS_ROUTE } from "@/lib/routes";

function asRole(role: string) {
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u1", email: "a@b.c", role, orgId: "org1" }, accessToken: "tok" },
    status: "authenticated",
  } as never);
}
async function mount(child: React.ReactNode = <p>sayfa içeriği</p>) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(<QueryClientProvider client={client}><DashboardLayout>{child}</DashboardLayout></QueryClientProvider>);
  await screen.findAllByRole("navigation"); // the notice gate has let the shell through
  return view;
}

beforeEach(() => {
  nav.pathname = "/reports";
  asRole("owner");
});

describe("menu: Son analizler", () => {
  it("opens the reports of that upload, never the landing page", async () => {
    await mount();
    const first = screen.getAllByRole("link", { name: /ikinci-hesap\.csv/ })[0];
    expect(first).toHaveAttribute("href", `${RECENT_ANALYSIS_ROUTE}?job=job-2`);
    expect(screen.getAllByRole("link", { name: /ilk-hesap\.csv/ })[0]).toHaveAttribute("href", "/reports?job=job-1");
    const hrefs = screen.getAllByRole("link").map((a) => a.getAttribute("href") ?? "");
    expect(hrefs.filter((h) => h.startsWith("/?job="))).toEqual([]);
  });
});

describe("the way home", () => {
  it("the logo and the breadcrumb's first step open the app home, not the landing page", async () => {
    await mount();
    const logo = screen.getAllByRole("link").filter((a) => a.getAttribute("aria-label")?.length);
    expect(logo[0]).toHaveAttribute("href", APP_HOME);
    const home = screen.getAllByRole("link", { name: "Ana ekran" });
    expect(home.length).toBeGreaterThan(0);
    for (const a of home) expect(a).toHaveAttribute("href", APP_HOME);
  });

  it("no link of the shell points at the bare landing page", async () => {
    await mount();
    expect(screen.getAllByRole("link").map((a) => a.getAttribute("href"))).not.toContain("/");
  });
});

describe("a page the server refuses a read-only member", () => {
  it.each(["/billing", "/reports", "/pnl", "/bekleyen-kayitlar"])("%s says no permission and points back to the week", async (path) => {
    nav.pathname = path;
    asRole("viewer");
    await mount();
    expect(screen.getByTestId("no-permission")).toBeInTheDocument();
    expect(screen.queryByText("sayfa içeriği")).toBeNull();
    expect(screen.getByRole("link", { name: "Bu hafta ekranına dön" })).toHaveAttribute("href", "/bu-hafta");
  });

  it("leaves the week alone for a read-only member, and every page for the owner", async () => {
    nav.pathname = "/bu-hafta";
    asRole("viewer");
    const first = await mount();
    expect(screen.getByText("sayfa içeriği")).toBeInTheDocument();
    first.unmount();
    nav.pathname = "/billing";
    asRole("owner");
    await mount();
    expect(screen.getByText("sayfa içeriği")).toBeInTheDocument();
    expect(screen.queryByTestId("viewer-refused-page")).toBeNull();
  });
});
