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

  it("counts as the summary does: an analysis that only waits for its rows is not a question of its own", async () => {
    org.focusMode = true;
    held.listHeldAnalyses.mockResolvedValue([
      { id: "a", filename: "bir.csv", min_confidence: 0.78, reasons: [{ code: "confidence_low", min_confidence: 0.78, threshold: 0.8 }], proves_balance: true, created_at: null, can_approve: true },
      { id: "b", filename: "iki.csv", min_confidence: 0.5, reasons: [{ code: "rows_waiting", count: 3, all_rows: true }], proves_balance: false, created_at: null, can_approve: true },
      { id: "c", filename: "uc.csv", min_confidence: 0.5, reasons: [{ code: "rows_waiting", count: 3, all_rows: true }], proves_balance: false, created_at: null, can_approve: true },
    ]);
    renderWithQuery(<HeldAnalysesSection />);
    expect(await screen.findByText("Onayınızı bekleyen 1 analiz")).toBeInTheDocument();
    expect(screen.getByText(/2 analiz daha kendi sorusu taşımıyor/)).toBeInTheDocument();
  });
});
