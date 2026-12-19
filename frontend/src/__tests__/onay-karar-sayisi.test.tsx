/**
 * /onay counts DECISIONS, not rows: one question held by sixteen rows is one decision that says how many rows it
 * touches; a technical failure of the pipeline is a status line, never something to approve or reject; and the
 * number in the header is the number the menu badge and /bu-hafta use (one hook, `useWaitingCounts`).
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, within } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";

const getProposedSettlements = vi.fn();
const getPossibleDuplicates = vi.fn();
const listPlanChanges = vi.fn();
const listHeldAnalyses = vi.fn();
const listHeldRows = vi.fn();
const getReviewQueue = vi.fn();
const listAccountQuestions = vi.fn();

vi.mock("@/lib/api/ledger", () => ({
  getProposedSettlements: (...a: unknown[]) => getProposedSettlements(...a),
  getPossibleDuplicates: (...a: unknown[]) => getPossibleDuplicates(...a),
  resolveSettlement: vi.fn(),
  resolveDuplicate: vi.fn(),
  resolveDuplicatesTogether: vi.fn(),
}));
vi.mock("@/lib/api/planChanges", () => ({
  listPlanChanges: (...a: unknown[]) => listPlanChanges(...a),
  decidePlanChange: vi.fn(),
  withdrawPlanChange: vi.fn(),
}));
vi.mock("@/lib/api/heldAnalyses", () => ({ listHeldAnalyses: (...a: unknown[]) => listHeldAnalyses(...a), rejectAnalysis: vi.fn() }));
vi.mock("@/lib/api/heldRows", () => ({ listHeldRows: (...a: unknown[]) => listHeldRows(...a) }));
vi.mock("@/lib/api/agentReview", () => ({
  getReviewQueue: (...a: unknown[]) => getReviewQueue(...a),
  approveHeldJob: vi.fn(),
  rejectHeldJob: vi.fn(),
}));
vi.mock("@/lib/api/accountQuestions", () => ({ listAccountQuestions: (...a: unknown[]) => listAccountQuestions(...a), answerAccountQuestion: vi.fn() }));
vi.mock("@/lib/api/decisionPacket", () => ({ getDecisionPacket: () => Promise.reject(new Error("no packet")) }));
vi.mock("@/lib/api/cfo", () => ({ approveJob: vi.fn() }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("next-auth/react", () => ({ useSession: () => ({ data: { user: { id: "u1", role: "owner" } }, status: "authenticated" }) }));

import OnayPage from "@/app/(dashboard)/onay/page";
import { rowQuestions, followsItsRows } from "@/lib/waiting-questions";

const row = (id: string, over: Record<string, unknown> = {}) => ({
  id, job_id: "j1", source: { job_id: "j1", filename: "ekstre.xls", document_id: null }, reasons: ["currency_unknown"],
  reason_labels: ["para birimi bilinmiyor"], confidence: 0.9, amount_cents: 1000, currency: null, currency_assumed: false,
  type: "expense", direction_file: null, description: `Satır ${id}`, vendor: null, transaction_date: "2026-03-01", document_id: null, ...over,
});

beforeEach(() => {
  getProposedSettlements.mockResolvedValue([]);
  getPossibleDuplicates.mockResolvedValue([]);
  listPlanChanges.mockResolvedValue({ changes: [], canDecide: false });
  listHeldAnalyses.mockResolvedValue([]);
  listHeldRows.mockResolvedValue([]);
  getReviewQueue.mockResolvedValue([]);
  listAccountQuestions.mockResolvedValue({ questions: [], canDecide: true });
});

describe("rowQuestions", () => {
  it("counts sixteen rows that all wait for the currency as one question", () => {
    const rows = Array.from({ length: 16 }, (_, i) => row(`r${i}`));
    expect(rowQuestions(rows as never)).toEqual({ questions: 1, currencyRows: 16 });
  });

  it("counts a file's direction question once and every other row on its own", () => {
    const rows = [
      row("a"), row("b"),
      row("c", { reasons: ["direction_unknown"], direction_file: "f1" }), row("d", { reasons: ["direction_unknown"], direction_file: "f1" }),
      row("e", { reasons: ["date_unreadable"] }), row("f", { reasons: ["amount_zero"] }),
    ];
    expect(rowQuestions(rows as never)).toEqual({ questions: 4, currencyRows: 2 });
  });

  it("treats an analysis that only waits for its rows as following their answer", () => {
    expect(followsItsRows({ reasons: [{ code: "rows_waiting", count: 16, all_rows: true }] })).toBe(true);
    expect(followsItsRows({ reasons: [{ code: "confidence_low" }] })).toBe(false);
  });
});

describe("/onay says how many decisions, not how many rows", () => {
  it("shows ONE decision for sixteen rows and the analysis that waits on them", async () => {
    listHeldRows.mockResolvedValue(Array.from({ length: 16 }, (_, i) => row(`r${i}`)));
    listHeldAnalyses.mockResolvedValue([
      { id: "a1", filename: "ekstre.xls", min_confidence: 0.4, can_approve: true, proves_balance: false, created_at: null,
        reasons: [{ code: "rows_waiting", count: 16, all_rows: true, summary: "" }] },
    ]);
    renderWithQuery(<OnayPage />);
    expect(await screen.findByText("1 karar sizi bekliyor")).toBeInTheDocument();
    expect(screen.queryByText("17 karar sizi bekliyor")).toBeNull();
    const line = await screen.findByTestId("rows-currency");
    expect(within(line).getByText("Para birimi: 16 satırı etkiliyor")).toBeInTheDocument();
  });

  it("keeps a technical failure out of the decisions: a status line, no approve or reject", async () => {
    getReviewQueue.mockResolvedValue([
      { id: "g1", agent_type: "cfo", created_at: "2026-12-01T00:00:00Z", technical: true,
        gate: { awaiting_review: true, min_confidence: 0.9, reasons: ["Başarısız adım: verifier."] } },
    ]);
    listHeldRows.mockResolvedValue([row("r1", { reasons: ["date_unreadable"] })]);
    renderWithQuery(<OnayPage />);
    expect(await screen.findByTestId("technical-status")).toHaveTextContent("Bir analiz adımı tamamlanamadı; sonuçlar eksik olabilir");
    expect(screen.queryByText(/verifier/i)).toBeNull();
    expect(screen.queryByRole("button", { name: "Onayla" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Reddet" })).toBeNull();
    expect(await screen.findByText("1 karar sizi bekliyor")).toBeInTheDocument(); // the row only: the failure is not a decision
  });

  it("names the step that really broke, in plain words, and still offers the way out", async () => {
    getReviewQueue.mockResolvedValue([
      { id: "g2", agent_type: "cfo", created_at: "2026-12-01T00:00:00Z", technical: true, failed_steps: ["cashflow"],
        gate: { awaiting_review: true, min_confidence: 0.9, reasons: ["Başarısız adım: cashflow."] } },
    ]);
    listHeldRows.mockResolvedValue([]);
    renderWithQuery(<OnayPage />);
    const status = await screen.findByTestId("technical-status");
    expect(status).toHaveTextContent("Nakit akışı tamamlanamadı");
    expect(status).not.toHaveTextContent(/cashflow/);
    expect(status).toHaveTextContent("Geri bildirim");
    expect(screen.getByRole("link", { name: "Aynı dosyayı yeniden yükleyin" })).toBeInTheDocument();
  });
});
