/** Pilot rehearsal 7, finding 1: the rows of a file whose account is not stated are answered with ONE question per file. */
import React from "react";
import { describe, it, expect, vi } from "vitest";
import { screen, fireEvent } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
import { AccountFileQuestion, splitAccountQuestions } from "@/components/approvals/AccountFileQuestion";
import type { LedgerRow } from "@/lib/api/ledger";

const row = (id: string, job: string, statesAccount: boolean, reason = "account_not_stated"): LedgerRow => ({
  id, transaction_date: "2026-12-01", amount_cents: 100, direction: "income", description: id, reason,
  account_question: { job_id: job, this_file: "ikinci.csv", other_file: "ilk.csv", this_states_account: statesAccount },
});

describe("AccountFileQuestion", () => {
  it("groups the held rows of one file into one question and leaves other holds alone", () => {
    const { groups, rest } = splitAccountQuestions([row("a", "j1", false), row("b", "j1", false), row("c", "j2", false), row("d", "j3", false, "same_amount_close_in_time")]);
    expect(groups.map((g) => g.length)).toEqual([2, 1]);
    expect(rest.map((r) => r.id)).toEqual(["d"]);
  });

  it("asks in plain words when the held file states no account, and answers for every row", () => {
    const onAnswer = vi.fn();
    const rows = [row("a", "j1", false), row("b", "j1", false)];
    renderWithQuery(<AccountFileQuestion rows={rows} busy={false} onAnswer={onAnswer} />);
    expect(screen.getByText(/Bu dosyada \(ikinci\.csv\) hesap numarası yazmıyor\. «ilk\.csv» yüklemesindeki 2 satırla aynı görünüyor: aynı hesabın ekstresi mi, başka bir hesap mı\?/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Aynı hesap: 2 satır eklenmez" }));
    expect(onAnswer).toHaveBeenLastCalledWith(rows, "exclude");
    fireEvent.click(screen.getByRole("button", { name: "Başka hesap: 2 satır eklenir" }));
    expect(onAnswer).toHaveBeenLastCalledWith(rows, "keep");
  });

  it("names the earlier file when it is the one that stated no account", () => {
    renderWithQuery(<AccountFileQuestion rows={[row("a", "j1", true)]} busy={false} onAnswer={vi.fn()} />);
    expect(screen.getByText(/«ilk\.csv» dosyasında hesap numarası yazmıyordu\. Bu dosyadaki \(ikinci\.csv\) 1 satır onunla aynı görünüyor/)).toBeInTheDocument();
  });
});
