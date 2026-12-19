/**
 * Prova 9: yükleme sonuç kartı, satır sayısı gelmeyen (başarısız ya da sayısız biten) koşuda "Dosya okunuyor"da takılmaz.
 */
import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { tr } from "@/lib/i18n/messages/tr";

const getJobStatus = vi.fn();
vi.mock("@/lib/api/cfo", () => ({ getJobStatus: (...a: unknown[]) => getJobStatus(...a) }));
vi.mock("@/hooks/useI18n", () => ({ useI18n: () => ({ locale: "tr", t: tr }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => React.createElement("a", { href, ...rest }, children),
}));

import { UploadResult } from "@/components/veri/UploadResult";

beforeEach(() => getJobStatus.mockReset());

describe("upload result card: a run that ended without row counts", () => {
  it("a failed run says the file was not processed and stops polling", async () => {
    getJobStatus.mockResolvedValue({ job_id: "j1", status: "failed", ingest: null, ledger_pending: false });
    render(<UploadResult jobId="j1" />);
    const card = await screen.findByTestId("upload-result");
    await waitFor(() => expect(card.textContent).toContain("Dosya işlenemedi; hiçbir satır toplamlara girmedi"));
    expect(card.textContent).not.toContain("Dosya okunuyor");
    await new Promise((r) => setTimeout(r, 50));
    expect(getJobStatus).toHaveBeenCalledTimes(1);
  });

  it("a completed run with no counts to show says so instead of waiting", async () => {
    getJobStatus.mockResolvedValue({ job_id: "j2", status: "completed", ingest: null, ledger_pending: false });
    render(<UploadResult jobId="j2" />);
    const card = await screen.findByTestId("upload-result");
    await waitFor(() => expect(card.textContent).toContain("bu dosya için satır sayıları gösterilemiyor"));
    expect(card.textContent).not.toContain("Dosya okunuyor");
  });

  it("a run that is still reading keeps saying it is reading", async () => {
    getJobStatus.mockResolvedValue({ job_id: "j3", status: "analyzing", ingest: null });
    render(<UploadResult jobId="j3" />);
    const card = await screen.findByTestId("upload-result");
    await waitFor(() => expect(card.textContent).toContain("Dosya okunuyor"));
  });
});
