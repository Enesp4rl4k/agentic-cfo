/** The compliance page shows a dash, no level and no percentage where nothing was measured. */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const { client } = vi.hoisted(() => ({ client: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/api/client", () => ({ apiClient: client }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import CompliancePage from "@/app/(dashboard)/compliance/page";

const REGULATIONS = {
  total_requirements: 0, compliant_count: 0, non_compliant_count: 0, partial_count: 0, compliance_coverage_pct: 0,
  frameworks: [], framework_scores: {}, gaps: [], audit_overdue_count: 0, alerts: [], recommendations: [], narrative: "",
};
const NO_SCORE = {
  overall_health_score: null, health_status: null, component_scores: {}, top_risks: [],
  critical_alert_count: null, warning_alert_count: null, recommendations: [], narrative: "",
};

async function analyse(summary: object, regulations: object = REGULATIONS) {
  client.post.mockResolvedValue({
    data: { data: { policies: null, violations: null, regulations, compliance_summary: summary }, error: null },
  });
  render(<CompliancePage />);
  fireEvent.click(screen.getByRole("button", { name: "Run Compliance Analysis" }));
  await screen.findByText("Health Score /100");
}

const above = (label: string) => screen.getByText(label).previousElementSibling!.textContent;
const score = () => screen.getByText("Health Score /100").parentElement!.previousElementSibling!.textContent;

afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("the compliance page", () => {
  it("has no score, level or coverage when nothing was measured", async () => {
    await analyse(NO_SCORE);
    expect(score()).toBe("—");
    expect(screen.getByText("Health Score /100").nextElementSibling).toBeNull();
    for (const label of ["Critical Alerts", "Warnings", "Reg. Coverage"]) expect(above(label)).toBe("—");
  });

  it("shows a measured score, a measured 0 included, as before", async () => {
    await analyse(
      { ...NO_SCORE, overall_health_score: 0, health_status: "critical", critical_alert_count: 2, warning_alert_count: 0 },
      { ...REGULATIONS, total_requirements: 4, non_compliant_count: 4 },
    );
    expect(score()).toBe("0");
    expect(screen.getByText("Health Score /100").nextElementSibling!.textContent).toBe("critical");
    expect(above("Critical Alerts")).toBe("2");
    expect(above("Warnings")).toBe("0");
    expect(above("Reg. Coverage")).toMatch(/0/);
  });
});
