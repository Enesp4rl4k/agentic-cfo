/**
 * Where every row of an upload went: "N satır okundu: A kaydedildi, B kararınızı bekliyor, C özet satırı atlandı",
 * the skipped lines viewable, a count that does not add up said out loud. Nothing disappears unseen.
 */
import React from "react";
import { describe, it, expect, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
import { IngestCounts } from "@/components/held-rows/IngestCounts";

const base = { rows_read: 8, processed: 5, held: 1, summary_lines_skipped: 2, skipped_lines: [] as Array<{ description: string; date: string }> };

describe("IngestCounts", () => {
  it("says how many rows were read and where each went", () => {
    renderWithQuery(<IngestCounts ingest={base} />);
    expect(screen.getByText("8 satır okundu: 5 satır işlendi, 1 kararınızı bekliyor, 2 özet satırı atlandı")).toBeInTheDocument();
  });

  it("never says a row entered the totals while its run waits for approval", () => {
    renderWithQuery(<IngestCounts ingest={{ ...base, totals: { state: "awaiting_approval", active: 0, held_duplicates: 0, excluded: 0, already: 0 } }} />);
    expect(screen.getByText(/5 satır onayınızı bekliyor ve henüz hiçbir toplamda değil/)).toBeInTheDocument();
    expect(screen.getByText("Onay bekleyenler ekranında onaylanır.")).toBeInTheDocument();
    expect(screen.queryByText(/kaydedildi|toplamlara girdi/)).not.toBeInTheDocument();
  });

  it("says when rows an earlier reading had counted were taken out of the totals, and when they were left in", () => {
    const totals = { state: "added" as const, active: 0, held_duplicates: 0, excluded: 0, already: 5 };
    const { unmount } = renderWithQuery(<IngestCounts ingest={{ ...base, totals: { ...totals, eski_okuma_ayrilan: 1 } }} />);
    expect(screen.getByText(/önceki okumasında gelir ya da gider sayılmış 1 satır toplamlardan çıkarıldı/)).toBeInTheDocument();
    expect(screen.queryByText(/toplamlarda kaldı/)).not.toBeInTheDocument();
    unmount();
    renderWithQuery(<IngestCounts ingest={{ ...base, totals: { ...totals, eski_okuma_kalan: 2 } }} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/2 satır devir ya da toplam satırı gibi görünüyor ama toplamlarda kaldı/);
  });
  it("counts only the ledger's active rows as in the totals and names the rows waiting for the question", () => {
    renderWithQuery(<IngestCounts ingest={{ ...base, processed: 5, totals: { state: "added", active: 2, held_duplicates: 3, excluded: 0, already: 1 } }} />);
    expect(screen.getByText(/2 satır toplamlara girdi/)).toBeInTheDocument();
    expect(screen.getByText(/3 satır daha önce yüklenmiş olabilir: toplamda değil/)).toBeInTheDocument();
    expect(screen.getByText(/1 satır zaten kayıtlıydı/)).toBeInTheDocument();
  });

  it("lists the skipped summary lines and the transfer postings", () => {
    renderWithQuery(
      <IngestCounts
        ingest={{ ...base, account_lines_skipped: 1, skipped_lines: [{ description: "Devreden Bakiye", date: "" }, { description: "Toplam", date: "05.01.2026" }] }}
      />,
    );
    expect(screen.getByText(/1 geçiş\/kapanış kaydı atlandı/)).toBeInTheDocument();
    expect(screen.getByText("Atlanan özet satırları")).toBeInTheDocument();
    expect(screen.getByText("Devreden Bakiye")).toBeInTheDocument();
    expect(screen.getByText("05.01.2026 · Toplam")).toBeInTheDocument();
  });

  it("raises an alert when rows could not be accounted for, and says another reader was used", () => {
    renderWithQuery(<IngestCounts ingest={{ ...base, unaccounted: 3, reader_fallback: true }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("3 satır hesaba katılamadı");
    expect(screen.getByText(/alternatif okuyucu kullanıldı/)).toBeInTheDocument();
  });

  it("renders nothing for an upload that reported no row counts", () => {
    const { container } = renderWithQuery(<IngestCounts ingest={{ processed: 2 }} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("IngestCounts: balance verification of a text statement", () => {
  it("says a text statement could not be verified against its balance, and never presents it as reconciled", () => {
    renderWithQuery(<IngestCounts ingest={{ ...base, balance_check: "unverified" }} />);
    expect(screen.getByText(/Bakiye ile doğrulanamadı/)).toBeInTheDocument();
    expect(screen.queryByText(/Bakiye zinciriyle doğrulandı/)).toBeNull();
  });

  it("never says a statement with held rows was verified as a whole: it names the verified and the waiting rows", () => {
    renderWithQuery(<IngestCounts ingest={{ ...base, balance_check: "verified_partial" }} />);
    expect(screen.getByText("Bakiye zinciriyle doğrulanan 5 satır; 1 satır kararınızı bekliyor.")).toBeInTheDocument();
    expect(screen.queryByText("Bakiye zinciriyle doğrulandı.")).toBeNull();
  });

  it("never says plain verified when rows sat outside the balance chain, and says how many", () => {
    renderWithQuery(<IngestCounts ingest={{ ...base, balance_check: "verified", outside_chain: 2 }} />);
    expect(screen.getByText(/2 satırın bakiyesi yok ve bakiye zincirinin dışında kalıyor/)).toBeInTheDocument();
    expect(screen.queryByText("Bakiye zinciriyle doğrulandı.")).toBeNull();
  });

  it("says when the balance chain verified it", () => {
    renderWithQuery(<IngestCounts ingest={{ ...base, balance_check: "verified" }} />);
    expect(screen.getByText("Bakiye zinciriyle doğrulandı.")).toBeInTheDocument();
  });
});

describe("IngestCounts: pages of a PDF that yielded no text", () => {
  const held = [{ file: "ekstre.pdf", pages: [{ page: 3, state: "hold" as const, tr: "3. sayfa taranmış görünüyor ve okunamadı; işlemler eksik olabilir", en: "page 3 looks scanned and could not be read; rows may be missing" }] }];
  const note = [{ file: "ekstre.pdf", pages: [{ page: 1, state: "note" as const, tr: "1. sayfada okunabilir metin yok (görsel/boş sayfa)", en: "page 1 has no readable text (image or blank page)" }] }];

  it("lists a page that may hide rows as an alert, with its reason", () => {
    renderWithQuery(<IngestCounts ingest={{ ...base, pages_not_read: held }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Okunamayan sayfalar");
    expect(screen.getByText(/3\. sayfa taranmış görünüyor ve okunamadı/)).toBeInTheDocument();
  });

  it("shows a decorative page as a plain note, also for an upload with no row counts", () => {
    renderWithQuery(<IngestCounts ingest={{ processed: 2, pages_not_read: note }} />);
    expect(screen.getByText("Okunamayan sayfalar")).toBeInTheDocument();
    expect(screen.getByText(/1\. sayfada okunabilir metin yok \(görsel\/boş sayfa\)/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
