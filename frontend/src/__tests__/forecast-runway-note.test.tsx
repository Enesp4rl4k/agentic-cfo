/**
 * The forecast page says the company's runway with the radar's own card (one number, one label, one statement
 * date): the upload link when the balance is old, "nakit bitmiş" / "1 aydan az" as that, and no runway column or
 * runway sub-line of its own in the scenario table and KPI strip (scenarios carry a 12-month net, not a second runway).
 */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render as rtlRender, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { box, radar } = vi.hoisted(() => ({
  box: { current: {} as Record<string, unknown> },
  radar: { current: undefined as Record<string, unknown> | undefined },
}));

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams("job=j1") }));
vi.mock("@/hooks/useBuHaftaRadar", () => ({
  useBuHaftaRadar: () => ({ query: { data: radar.current, isLoading: false }, fmt: (v: number) => String(v), locale: "tr-TR" }),
}));
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true }) }));
vi.mock("@/hooks/useCFO", () => ({ useDashboard: () => ({ data: box.current, isLoading: false, error: null }) }));
vi.mock("@/hooks/useCurrencyFormat", () => ({
  useCurrencyFormat: () => (n: number) => String(n),
  useCurrencySymbol: () => "₺",
}));
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "o", name: "T", locale: "tr-TR", base_currency: "TRY" }, loading: false, error: null,
    refresh: () => {}, hasTrPack: true, focusMode: false, baseCurrency: "TRY", locale: "tr-TR",
  }),
}));
vi.mock("recharts", () => {
  const Null = () => null;
  const Box = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return {
    ComposedChart: Box, Area: Null, Line: Null, Bar: Null, XAxis: Null, YAxis: Null, CartesianGrid: Null,
    Tooltip: Null, ResponsiveContainer: Box, Legend: Null, ReferenceLine: Null,
  };
});

const render = (ui: React.ReactElement) =>
  rtlRender(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);

import ForecastPage from "@/app/(dashboard)/forecast/page";

const dashboard = () => ({
  alerts: [],
  forecast: {
    narrative: "",
    scenarios: { base: { label: "Base", description: "", runway_months: 7, twelve_month_net: -1000, months: [] } },
    runway: { status: "computed", message: "Raporun kendi cümlesi", runway_months: 7, months_needed: 3, months_used: 3, beyond_horizon: false },
  },
});
const companyRunway = (over: Record<string, unknown>) => ({
  runway: { status: "computed", message: "Mesaj", months_needed: 3, months_used: 3, beyond_horizon: false, upload_path: "/upload", ...over },
});

describe("forecast runway note", () => {
  it("links to /upload when the balance is old", () => {
    box.current = dashboard();
    radar.current = companyRunway({ stale: true, runway_months: 1.5, level: "warning" });
    render(<ForecastPage />);
    expect(screen.getByTestId("runway-upload").getAttribute("href")).toBe("/upload");
  });

  it("says cash that is already gone as that, once, from the radar's card", () => {
    box.current = dashboard();
    radar.current = companyRunway({ stale: false, runway_months: 0, level: "critical", cash_gone: true, basis: "known" });
    render(<ForecastPage />);
    expect(screen.getByTestId("runway-value")).toHaveTextContent("Nakit bitmiş");
    expect(screen.queryByText("7 ay")).toBeNull();
  });

  it("has no upload link when the balance is current, and says under a month as that", () => {
    box.current = dashboard();
    radar.current = companyRunway({ stale: false, runway_months: 0.4, level: "critical" });
    render(<ForecastPage />);
    expect(screen.queryByTestId("runway-upload")).toBeNull();
    expect(screen.getByTestId("runway-value")).toHaveTextContent("1 aydan az");
  });

  it("shows the radar's figure, never the report's own scenario runway, and says 'not computed' with no basis", () => {
    box.current = dashboard();
    radar.current = companyRunway({ runway_months: 21.8 });
    const { unmount } = render(<ForecastPage />);
    expect(screen.getByTestId("runway-value")).toHaveTextContent("21,8 ay");
    expect(document.body.textContent).not.toContain("Raporun kendi cümlesi");
    expect(document.body.textContent).not.toContain("7 ay");
    unmount();
    radar.current = { runway: null };
    render(<ForecastPage />);
    expect(screen.getByTestId("company-runway-unavailable")).toHaveTextContent("hesaplanmadı");
    expect(screen.queryByTestId("runway-value")).toBeNull();
  });
});
