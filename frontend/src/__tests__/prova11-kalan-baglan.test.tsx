/**
 * Prova 11, kalan bulgular (9): "Analiz başlatıldı." is a progress notice. Once the result card holds the counts it is
 * not left standing under them; a failed or skipped start keeps its sentence.
 */
import React from "react";
import { describe, it, expect, vi } from "vitest";
import { render, waitFor } from "@testing-library/react";

const getJobStatus = vi.fn();
vi.mock("@/lib/api/cfo", () => ({ getJobStatus: (...a: unknown[]) => getJobStatus(...a) }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);

import { UploadResult } from "@/components/veri/UploadResult";
import { settledMessage } from "@/lib/upload-message";

describe("settledMessage", () => {
  it("drops the started notice only once the result is in, and only when the analysis really started", () => {
    expect(settledMessage("Analiz başlatıldı.", "queued", false)).toBe("Analiz başlatıldı.");
    expect(settledMessage("Analiz başlatıldı.", "queued", true)).toBeUndefined();
    expect(settledMessage("Analiz başlatıldı.", "inline", true)).toBeUndefined();
    expect(settledMessage("2 belge tek analizde birleştirildi. Analiz başlatıldı.", "queued", true)).toBe("2 belge tek analizde birleştirildi.");
  });

  it("keeps a sentence that says the start failed or was skipped", () => {
    const failed = "Dosya kaydedildi; analiz başlatılamadı, Belgeler sayfasından tekrar deneyin.";
    expect(settledMessage(failed, "failed", true)).toBe(failed);
    expect(settledMessage("Dosya kaydedildi.", "not_requested", true)).toBe("Dosya kaydedildi.");
    expect(settledMessage(undefined, "queued", true)).toBeUndefined();
  });
});

describe("UploadResult tells its card when the answer is in", () => {
  it("calls onSettled when the counts arrive, not before", async () => {
    const onSettled = vi.fn();
    getJobStatus.mockResolvedValueOnce({ status: "running", ingest: null, ledger_pending: true });
    getJobStatus.mockResolvedValue({
      status: "completed", ledger_pending: false,
      ingest: { read: 3, accepted: 3, held: 0, totals: { state: "applied" } },
    });
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      render(<UploadResult jobId="j1" onSettled={onSettled} />);
      await waitFor(() => expect(getJobStatus).toHaveBeenCalled());
      expect(onSettled).not.toHaveBeenCalled();
      await vi.advanceTimersByTimeAsync(2500);
      await waitFor(() => expect(onSettled).toHaveBeenCalledTimes(1));
    } finally {
      vi.useRealTimers();
    }
  });
});
