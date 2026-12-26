import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { MissingInputs } from "@/components/cto/MissingInputs";
import { normalizeCTOResult } from "@/lib/cto-result";

const missing = (summary: object) =>
  normalizeCTOResult({ cto_summary: { overall_health_score: 1.6, score_scale: "risk_0_10", ...summary } })!.cto_summary!.missing_inputs;

describe("what the technology score was calculated without", () => {
  it("is said under the score", () => {
    render(<MissingInputs keys={missing({ missing_inputs: ["tech_debt", "velocity_trend"] })} />);
    expect(screen.getByText("Eksik veriyle hesaplandı. Ölçülmeyen: teknik borç, hız eğilimi.")).toBeInTheDocument();
  });

  it("is silent when nothing is missing or an older result does not say", () => {
    const { container } = render(<MissingInputs keys={[...missing({ missing_inputs: [] }), ...missing({})]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
