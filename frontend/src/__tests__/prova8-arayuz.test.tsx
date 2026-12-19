/**
 * Prova 8: sonuç kartı yükleme ekranında, Belgeler listesi gerçek durumu, kırık zincir açıklaması, hesaplanamayan radar.
 */
import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { tr } from "@/lib/i18n/messages/tr";

const getJobStatus = vi.fn();
const listJobs = vi.fn();
vi.mock("@/lib/api/cfo", () => ({ getJobStatus: (...a: unknown[]) => getJobStatus(...a), listJobs: (...a: unknown[]) => listJobs(...a) }));
vi.mock("@/hooks/useI18n", () => ({ useI18n: () => ({ locale: "tr", t: tr }) }));
vi.mock("@/hooks/useOrgSettings", () => ({ useOrgSettings: () => ({ org: { locale: "tr-TR", base_currency: "TRY" } }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import { FileDirectionCard } from "@/components/held-rows/FileDirectionCard";
import { RecentUploads } from "@/components/veri/RecentUploads";
import { UploadResult } from "@/components/veri/UploadResult";
import { Section } from "@/components/bu-hafta/Section";

beforeEach(() => {
  getJobStatus.mockReset();
  listJobs.mockReset();
});
afterEach(() => vi.useRealTimers());

describe("the result card on the screen the upload was made on", () => {
  it("says where every row went, as the counts the pending-rows screen reads", async () => {
    getJobStatus.mockResolvedValue({
      ingest: { rows_read: 7, processed: 0, held: 1, summary_lines_skipped: 0, totals: { state: "awaiting_approval", active: 0, held_duplicates: 0, excluded: 0, already: 0 } },
      ledger_pending: false,
    });
    render(<UploadResult jobId="j1" />);
    const card = await screen.findByTestId("upload-result");
    await waitFor(() => expect(card.textContent).toContain("7 satır okundu"));
    expect(card.textContent).toContain("onayınızı bekliyor ve henüz hiçbir toplamda değil");
    expect(card.querySelector("a")?.getAttribute("href")).toBe("/bekleyen-kayitlar?job=j1");
  });

  it("says the file is being read while the counts do not exist yet, and invents no number", async () => {
    getJobStatus.mockResolvedValue({ ingest: null, ledger_pending: false });
    render(<UploadResult jobId="j2" />);
    const card = await screen.findByTestId("upload-result");
    expect(card.textContent).toContain(tr.baglan.resultReading);
    expect(card.textContent).not.toMatch(/\d+ satır okundu/);
  });
});

describe("the Belgeler list follows the real status", () => {
  it("asks again while a job is queued, and shows its real status when it changes", async () => {
    vi.useFakeTimers();
    const job = (status: string) => [{ job_id: "a", status, filename: "ekstre.pdf", created_at: "2026-12-19T10:00:00Z", completed_at: null }];
    listJobs.mockResolvedValueOnce(job("pending")).mockResolvedValue(job("completed"));
    render(<RecentUploads version={0} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(10); });
    expect(document.body.textContent).toContain("Sırada");
    await act(async () => { await vi.advanceTimersByTimeAsync(3100); });
    expect(document.body.textContent).toContain("Rotada");
    expect(document.body.textContent).not.toContain("Sırada");
    const calls = listJobs.mock.calls.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(10_000); });
    expect(listJobs.mock.calls.length).toBe(calls);   // a resting state is not polled
  });
});

describe("a file held for a broken balance chain says where it breaks", () => {
  const file = (question: Record<string, unknown>) => ({
    job_id: "j", file_key: "k", reason: "no_signal" as const, identity: false, rows: 7, options: ["as_read" as const],
    question: { columns: [], samples: [], ...question },
  });
  it("shows the one sentence of the file", () => {
    const note = "Bakiye zinciri 05.12.2026 tarihli “CIKIS 2 (KIRIK)” satırında tutmuyor; bu dosyanın satırları bu yüzden bekliyor.";
    render(<FileDirectionCard file={file({ note, chain_break: { index: 3, date: "2026-12-05", description: "CIKIS 2 (KIRIK)" } })} pending={false} canRemember={false} onAnswer={() => {}} />);
    expect(document.body.textContent).toContain(note);
  });
  it("shows no note for a file with no break to name", () => {
    render(<FileDirectionCard file={file({ note: "Tutarların yönünü gösteren bir sütun ya da işaret bulunamadı." })} pending={false} canRemember={false} onAnswer={() => {}} />);
    expect(document.body.textContent).not.toContain("Bakiye zinciri");
  });
});

describe("a section whose radar could not be computed", () => {
  it("says why, in the server's words, and shows none of its figures", () => {
    const query = { isLoading: false, isError: true, refetch: () => {}, unavailable: "hesaplanamadı: veri tabanı şu an meşgul; birkaç saniye sonra yeniden deneyin" };
    render(<Section title="Nakit" query={query}><p>13 haftalık rakam</p></Section>);
    expect(document.body.textContent).toContain("Hesaplanamadı: veri tabanı şu an meşgul");
    expect(document.body.textContent).not.toContain("13 haftalık rakam");
  });
});
