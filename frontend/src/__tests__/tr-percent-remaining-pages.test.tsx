/** Percentages on the CTO, COO and CEO cards follow the reader's locale; the numbers themselves do not change. */
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render } from "@testing-library/react";

const orgState = vi.hoisted(() => ({ locale: "tr-TR" }));

vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: orgState.locale, base_currency: "TRY" },
    loading: false,
    error: null,
    refresh: () => {},
    hasTrPack: orgState.locale.startsWith("tr"),
    baseCurrency: "TRY",
    locale: orgState.locale,
  }),
}));

import { InfraSection, IncidentSection, VelocitySection } from "@/components/cto/CTOSections";
import { OKRWeightedScorecard } from "@/components/ceo/OKRScorecard";

function renderCards() {
  return render(
    <>
      <InfraSection
        data={{
          total_cost_cents: 100, waste_estimate_cents: 0, mom_change_pct: -5.6,
          top_cost_drivers: [{ service: "EC2", cost_cents: 100, pct: 62 }, { service: "S3", cost_cents: 1, pct: 3.5 }],
          by_environment: {}, alerts: [], narrative: "",
        }}
      />
      <IncidentSection
        data={{
          total_incidents: 8, by_severity: {}, mttr_hours: null, mttd_hours: null, sla_breach_count: 1,
          // 57.5.toFixed(0) is "58"; dividing by 100 first would print 57.
          sla_breach_pct: 57.5, recurring_services: [], trend: "stable", alerts: [], narrative: "",
        }}
      />
      <VelocitySection
        data={{
          sprints_analyzed: 1, avg_velocity: 30, velocity_trend: "up", predictability_score: 0.8, carryover_ratio: 0.1,
          bottlenecks: [], sprint_series: [{ sprint: "S1", planned: 40, completed: 35, completion_rate_pct: 87.5 }],
          narrative: "",
        }}
      />
      <OKRWeightedScorecard
        companyScore={0.7}
        objectives={[{ objective_id: "o1", name: "Nakit", weight: 0.4, score: 0.7, momentum: "up", key_results: [] }]}
      />
    </>,
  );
}

describe("percentages on the remaining pages", () => {
  afterEach(() => {
    cleanup();
    orgState.locale = "tr-TR";
  });

  it("writes them the Turkish way", () => {
    const text = renderCards().container.textContent!;
    for (const shown of ["-%5,6", "%62", "%3,5", "(%58)", "%80", "%10", "%88", "%40,0"]) expect(text).toContain(shown);
    expect(text).not.toContain("%62,0");
  });

  it("keeps English as it was", () => {
    orgState.locale = "en-US";
    const text = renderCards().container.textContent!;
    for (const shown of ["-5.6%", "62%", "3.5%", "(58%)", "80%", "10%", "88%", "40.0%"]) expect(text).toContain(shown);
  });
});

describe("OKR scorecard scores", () => {
  afterEach(() => {
    cleanup();
    orgState.locale = "tr-TR";
  });

  function scorecardText() {
    return render(
      <OKRWeightedScorecard
        companyScore={0.45}
        objectives={[
          { objective_id: "o1", name: "Nakit", weight: 1, score: 0.45, momentum: "up", key_results: [{ name: "Tahsilat", progress: 0.325 }] },
          { objective_id: "o2", name: "Marj", weight: 0, score: 0, momentum: "stable", key_results: [] },
        ]}
      />,
    ).container.textContent!;
  }

  it("writes them the Turkish way", () => {
    const text = scorecardText();
    // company score, score, weighted score, average, weighted average, key result
    for (const shown of ["Şirket Puanı%45", "Puan: %45", "Ağ. Puan: %45", "Ortalama Puan%45", "Ağırlıklı Ortalama%45", "%32,5"]) expect(text).toContain(shown);
    expect(text).not.toMatch(/\d%/);
    expect(text).toContain("Puan: Veri yok");
    expect(text).toContain("Ağ. Puan: Veri yok");
  });

  it("keeps English as it was", () => {
    orgState.locale = "en-US";
    const text = scorecardText();
    for (const shown of ["Company score45%", "Score: 45%", "Weighted score: 45%", "Average score45%", "Weighted average45%", "32.5%"]) expect(text).toContain(shown);
    expect(text).toContain("Score: No data");
  });
});
