/** Pilot rehearsal 7, finding 5: the approvals screen of a pilot company draws no decision packet (hiring, spend options)
 * under a bank statement; with the pilot menu off the packet is asked for as before. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";

const { held, packet, org } = vi.hoisted(() => ({
  held: { listHeldAnalyses: vi.fn(), rejectAnalysis: vi.fn() },
  packet: { getDecisionPacket: vi.fn() },
  org: { focusMode: true },
}));
vi.mock("@/lib/api/heldAnalyses", () => held);
vi.mock("@/lib/api/cfo", () => ({ approveJob: vi.fn() }));
vi.mock("@/lib/api/decisionPacket", () => packet);
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({ org: { org_id: "o" }, loading: false, error: null, refresh: () => {}, hasTrPack: true, focusMode: org.focusMode, sizeProfile: null, baseCurrency: "TRY", locale: "tr-TR" }),
}));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import { HeldAnalysesSection } from "@/components/held-analyses/HeldAnalysesSection";

beforeEach(() => {
  vi.clearAllMocks();
  held.listHeldAnalyses.mockResolvedValue([
    { id: "job-1", filename: "ekstre.csv", min_confidence: 0.78, reasons: [{ code: "confidence_low", min_confidence: 0.78, threshold: 0.8 }], proves_balance: true, created_at: null, can_approve: true },
  ]);
  packet.getDecisionPacket.mockRejectedValue(new Error("no packet"));
});

describe("held analyses in the pilot", () => {
  it("does not ask for or draw the decision packet", async () => {
    org.focusMode = true;
    renderWithQuery(<HeldAnalysesSection />);
    expect(await screen.findByText("ekstre.csv")).toBeInTheDocument();
    expect(packet.getDecisionPacket).not.toHaveBeenCalled();
  });

  it("with the pilot menu off, the packet is asked for as before", async () => {
    org.focusMode = false;
    renderWithQuery(<HeldAnalysesSection />);
    expect(await screen.findByText("ekstre.csv")).toBeInTheDocument();
    await vi.waitFor(() => expect(packet.getDecisionPacket).toHaveBeenCalledWith("job-1"));
  });
});
