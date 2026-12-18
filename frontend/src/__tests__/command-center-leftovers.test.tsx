/** Command Center leftovers: metric chips speak plain language, the empty cross-signal state is plain Turkish. */
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("@/hooks/useI18n", async () => {
  const { tr } = await import("@/lib/i18n/messages/tr");
  return { useI18n: () => ({ locale: "tr", t: tr }) };
});
vi.mock("@/lib/api/semantic", () => ({ metricSimulationHref: () => "/simulation" }));

import { DecisionBriefPanel } from "@/components/ui/decision-brief-panel";
import { CrossAgentIntelligence } from "@/components/ui/cross-agent-intelligence";
import { metricChipLabel } from "@/lib/metric-label";
import { tr } from "@/lib/i18n/messages/tr";

const brief = {
  period: "2026-11", currency: "TRY", locale: "tr-TR", headline: "Şirket sağlığı 80/100", health_score: 80,
  findings: [
    { domain: "finance", severity: "high", statement: "Nakit azalıyor.", confidence: 0.9,
      metric_ids: ["finance.runway_months", "finance.not_a_known_metric"] },
  ],
  options: [], recommendation: null, conflicts: [], awaiting_review: false,
  generated_at: "2026-12-01T00:00:00Z", schema_version: "1",
} as never;

describe("metric chips", () => {
  it("shows a plain label for a known id and renders nothing for an unknown one", () => {
    const { container } = render(<DecisionBriefPanel brief={brief} />);
    expect(screen.getByText("Nakit yeterlilik süresi")).toBeTruthy();
    expect(container.textContent).not.toContain("finance.");
    expect(container.textContent).not.toContain("not_a_known_metric");
  });

  it("maps only the ids it knows", () => {
    expect(metricChipLabel(tr.ccLeftovers.metrics, "people.attrition_rate")).toBe("Personel ayrılma oranı");
    expect(metricChipLabel(tr.ccLeftovers.metrics, "toString")).toBeNull();
    expect(metricChipLabel(tr.ccLeftovers.metrics, "x.y")).toBeNull();
  });
});

describe("cross-signal empty state", () => {
  it("is plain Turkish with no jargon", () => {
    const ctx = { last_cfo_result: null, last_chro_result: null, last_cto_result: null, last_cmo_result: null, last_risk_result: null } as never;
    const { container } = render(<CrossAgentIntelligence context={ctx} />);
    expect(screen.getByText(tr.ccLeftovers.crossEmptyTitle)).toBeTruthy();
    expect(container.textContent?.toLowerCase()).not.toContain("cross-domain");
    expect(container.textContent?.toLowerCase()).not.toContain("korelasyon");
    expect(container.textContent?.toLowerCase()).not.toContain("agent");
  });
});

describe("a brief without a health score", () => {
  it("draws no 0/100 or any other number badge, and keeps the headline as the server wrote it", () => {
    const noScore = { ...(brief as object), health_score: null, headline: "Şirket sağlığı için ölçülmüş bir mali rakam yok; puan verilmiyor." } as never;
    const { container } = render(<DecisionBriefPanel brief={noScore} />);
    expect(container.textContent).not.toMatch(/\d+\/100/);
    expect(screen.getByText(/puan verilmiyor/)).toBeTruthy();
  });
});
