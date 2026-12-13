/**
 * Findings 14 and 15: a rejection carries only the reason the person wrote, a blank-named company still
 * shows under a neutral label, and a currency change is explained and confirmed.
 */
import React from "react";
import { describe, it, expect, vi, afterEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";

const { api, post } = vi.hoisted(() => ({
  api: { getPendingActions: vi.fn(), approveAction: vi.fn(), rejectAction: vi.fn() },
  post: vi.fn(),
}));

vi.mock("@/lib/api/actions", () => api);
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", locale: "tr-TR", base_currency: "TRY" },
    loading: false,
    error: null,
    refresh: () => {},
  }),
}));

import { getMessages } from "@/lib/i18n";
import { ActionCenter } from "@/components/ActionCenter";
import { CurrencyChangeDialog } from "@/components/org/CurrencyChangeDialog";
import { DecisionList } from "@/components/decisions/DecisionList";
import { orgDisplayName } from "@/lib/org-name";
import type { DecisionEntry } from "@/lib/api/decisionRecords";

const tr = getMessages("tr");

const action = {
  id: "a1", debate_id: "d1", description: "Vergi ödemesi için EFT taslağı hazırla",
  responsible_agent: "cfo", status: "pending", created_at: "2026-11-21T00:00:00Z",
};

afterEach(() => vi.clearAllMocks());

describe("rejecting an action", () => {
  async function open() {
    api.getPendingActions.mockResolvedValue([action]);
    api.rejectAction.mockResolvedValue({ status: "rejected" });
    renderWithQuery(<ActionCenter />);
    fireEvent.click(await screen.findByLabelText("Reddet"));
    return screen.findByLabelText(tr.decisionGuards.reject.reasonLabel);
  }

  it("offers an optional reason and sends none when the person writes none", async () => {
    const box = await open();
    expect((box as HTMLTextAreaElement).value).toBe("");
    expect(screen.getByText(tr.decisionGuards.reject.hint)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: tr.decisionGuards.reject.confirm }));
    await waitFor(() => expect(api.rejectAction).toHaveBeenCalledWith("a1", ""));
  });

  it("sends exactly what the person typed", async () => {
    const box = await open();
    fireEvent.change(box, { target: { value: "  Bütçe bu çeyrek yok  " } });
    fireEvent.click(screen.getByRole("button", { name: tr.decisionGuards.reject.confirm }));
    await waitFor(() => expect(api.rejectAction).toHaveBeenCalledWith("a1", "Bütçe bu çeyrek yok"));
  });

  it("leaves the action pending when the person cancels", async () => {
    await open();
    fireEvent.click(screen.getByRole("button", { name: tr.decisionGuards.reject.cancel }));
    expect(api.rejectAction).not.toHaveBeenCalled();
    expect(screen.getByText(action.description)).toBeTruthy();
  });
});

describe("rejectAction request", () => {
  it("posts null, never a sentence we wrote, when there is no reason", async () => {
    vi.resetModules();
    vi.doMock("@/lib/api/client", () => ({ apiClient: { post, get: vi.fn() } }));
    post.mockResolvedValue({ data: {} });
    const real = await vi.importActual<typeof import("@/lib/api/actions")>("@/lib/api/actions");
    await real.rejectAction("a1");
    await real.rejectAction("a2", "   ");
    await real.rejectAction("a3", " gerek yok ");
    expect(post.mock.calls).toEqual([
      ["/actions/a1/reject", { reason: null }],
      ["/actions/a2/reject", { reason: null }],
      ["/actions/a3/reject", { reason: "gerek yok" }],
    ]);
  });
});

describe("decision log", () => {
  const rejected: DecisionEntry = {
    id: "d1", kind: "action_decision", target_type: "boardroom_action", target_id: "a1", outcome: "rejected",
    decided_by: "u1", decided_via: "human", rule_id: null, decided_at: "2026-12-12T10:00:00Z", reason: null,
    evidence_refs: [], before: null, after: null, supersedes_id: null, superseded_by_id: null,
  };
  it("says no reason was given instead of showing nothing or an invented one", () => {
    render(<DecisionList entries={[rejected]} />);
    expect(screen.getByText(tr.decisionGuards.reasonNotGiven)).toBeTruthy();
  });
  it("shows the person's own reason when there is one", () => {
    render(<DecisionList entries={[{ ...rejected, reason: "Bütçe yok" }]} />);
    expect(screen.getByText("Bütçe yok")).toBeTruthy();
    expect(screen.queryByText(tr.decisionGuards.reasonNotGiven)).toBeNull();
  });
});

describe("company name display", () => {
  it("shows a neutral label for a blank name and the name otherwise", () => {
    expect(orgDisplayName("   ", tr.decisionGuards.untitledCompany)).toBe("Adsız şirket");
    expect(orgDisplayName(null, tr.decisionGuards.untitledCompany)).toBe("Adsız şirket");
    expect(orgDisplayName(" Kaya Mensucat ", tr.decisionGuards.untitledCompany)).toBe("Kaya Mensucat");
  });
});

describe("currency change dialog", () => {
  it("explains what changes and what does not, and only changes on confirmation", () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(<CurrencyChangeDialog change={{ from: "TRY", to: "USD", rows: 12 }} busy={false} onConfirm={onConfirm} onCancel={onCancel} />);
    expect(screen.getByText(/12 kayıt USD toplamlarının dışında kalır/)).toBeTruthy();
    expect(screen.getByText(tr.decisionGuards.currencyChange.kept)).toBeTruthy();
    expect(screen.getByText(tr.decisionGuards.currencyChange.noRate)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: tr.decisionGuards.currencyChange.cancel }));
    expect(onCancel).toHaveBeenCalled();
    expect(onConfirm).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: tr.decisionGuards.currencyChange.confirm }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });
  it("renders nothing when no change is pending", () => {
    render(<CurrencyChangeDialog change={null} busy={false} onConfirm={() => {}} onCancel={() => {}} />);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
