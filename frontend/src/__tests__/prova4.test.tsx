/**
 * Pilot rehearsal 4 (2026-12-18): what the screens may claim. A period with nothing measured is not "checked"; a held
 * company view names the file; the file's result says an assumed currency; a remembered format is never listed by an
 * internal id; one setup count; no order-like sentence in the Command Centre.
 */
import React from "react";
import { readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";

vi.mock("@/hooks/useI18n", async () => {
  const { tr } = await import("@/lib/i18n/messages/tr");
  return { useI18n: () => ({ locale: "tr", t: tr }) };
});
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/lib/api/semantic", () => ({ metricSimulationHref: () => "/simulation" }));
const queue = vi.hoisted(() => ({ getReviewQueue: vi.fn(), approveHeldJob: vi.fn(), rejectHeldJob: vi.fn() }));
vi.mock("@/lib/api/agentReview", () => queue);

import { DecisionBriefPanel } from "@/components/ui/decision-brief-panel";
import { ReviewQueueCard } from "@/components/command-center/ReviewQueueCard";
import { IngestCounts } from "@/components/held-rows/IngestCounts";
import { DirectionMappings } from "@/components/held-rows/DirectionMappings";
import { kurulumAdimlari } from "@/lib/kurulum-adimlari";

const emptyBrief = {
  period: "2026-12", currency: "TRY", locale: "tr-TR", headline: "Nakit ömrü ve kâr marjı ölçülemedi; şirket sağlığı için puan verilmiyor.",
  health_score: null, nothing_measured: true,
  findings: [{ domain: "general", severity: "info", statement: "Nakit ömrü ve kâr marjı ölçülemedi; bir uyarı olup olmadığı söylenemiyor.", confidence: 1, metric_ids: [] }],
  options: [], recommendation: null, conflicts: [], awaiting_review: false, generated_at: "2026-12-18T00:00:00Z", schema_version: "1",
} as never;

describe("decision brief with nothing measured", () => {
  it("shows no 'Kontrolden geçti' badge and no confidence percentage", () => {
    const { container } = render(<DecisionBriefPanel brief={emptyBrief} />);
    expect(screen.getByText(/kâr marjı ölçülemedi; bir uyarı olup olmadığı söylenemiyor/)).toBeTruthy();
    expect(container.textContent).not.toContain("Kontrolden geçti");
    expect(container.textContent).not.toMatch(/%\d+/);
  });

  it("keeps the badge and the confidence of a measured period", () => {
    const measured = { ...(emptyBrief as object), nothing_measured: false, health_score: 80, headline: "Şirket sağlığı 80/100" } as never;
    const { container } = render(<DecisionBriefPanel brief={measured} />);
    expect(container.textContent).toContain("Kontrolden geçti");
    expect(container.textContent).toMatch(/%100/);
  });
});

describe("approvals name the file", () => {
  it("says which file the held company view was computed after, and what approving does", async () => {
    queue.getReviewQueue.mockResolvedValue([
      { id: "j1", agent_type: "cfo", created_at: "2026-12-18T00:00:00Z", technical: false, failed_steps: [],
        source_file: "acik-alacaklar.csv", gate: { awaiting_review: true, min_confidence: 0.9, reasons: ["Şirketin para birimi seçilmedi."] } },
    ]);
    renderWithQuery(<ReviewQueueCard />);
    await waitFor(() => expect(screen.getByTestId("review-source-file")).toHaveTextContent("Şu dosyadan sonra hesaplandı: acik-alacaklar.csv"));
    expect(screen.getByText(/Onaylarsanız bu görünüm şirketin güncel rakamlarına yazılır/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "acik-alacaklar.csv sonrası görünümü onayla" })).toBeTruthy();
  });

  it("says when the file is not on record instead of leaving the row unnamed", async () => {
    queue.getReviewQueue.mockResolvedValue([{ id: "j2", agent_type: "cfo", created_at: "x", technical: false, failed_steps: [], source_file: null, gate: null }]);
    renderWithQuery(<ReviewQueueCard />);
    await waitFor(() => expect(screen.getByTestId("review-source-file")).toHaveTextContent("hangi dosyadan sonra hesaplandığı kayıtlı değil"));
  });
});

describe("file result and remembered formats", () => {
  it("states the currency taken for a file that does not write one", () => {
    renderWithQuery(<IngestCounts ingest={{ rows_read: 6, processed: 6, held: 0, currency_assumed: 6, currency_assumed_codes: ["TRY"] }} />);
    expect(screen.getByTestId("ingest-currency-assumed")).toHaveTextContent("Dosyada para birimi yazmıyor; şirket para birimi TRY sayıldı (6 satır)");
  });

  it("says nothing about currency when none was assumed", () => {
    renderWithQuery(<IngestCounts ingest={{ rows_read: 6, processed: 6, held: 0, currency_assumed: 0, currency_assumed_codes: [] }} />);
    expect(screen.queryByTestId("ingest-currency-assumed")).toBeNull();
  });

  it("never lists a remembered format by its internal signature", () => {
    const m = { id: "m1", signature: "c3f7c462b551b825876986ce", reason: "sign_unconfirmed", answer: "sign_correct", columns: "", created_at: null, account: null, standing: false } as never;
    const { container } = renderWithQuery(<DirectionMappings mappings={[m]} pending={false} canRevoke={false} onRevoke={() => {}} />);
    expect(container.textContent).not.toContain("c3f7c462b551b825876986ce");
    expect(container.textContent).toContain("Adı kayıtlı olmayan ekstre biçimi");
  });
});

describe("one setup count", () => {
  const durum = (over: object) => ({
    firma: { var: true }, veri: { analiz_sayisi: 1, parasut_bagli: false }, tamamlanan_analiz: 1,
    analizler: { calisan: 0 }, onay_bekleyen: [], otomatik: { eposta: false, parasut_otomatik: false }, ...over,
  }) as never;

  it("counts four required steps; the strip and the page read the same function", () => {
    expect(kurulumAdimlari(durum({}), false)).toMatchObject({ tamam: 3, toplam: 4 });
    expect(kurulumAdimlari(durum({}), true)).toMatchObject({ tamam: 4, toplam: 4 });
    // an analysis that still waits for approval is a step in progress, not a done one (the page said 1/4, the strip 2 left)
    expect(kurulumAdimlari(durum({ onay_bekleyen: [{}] }), false)).toMatchObject({ tamam: 2, toplam: 4 });
    expect(kurulumAdimlari(durum({ tamamlanan_analiz: 0, veri: { analiz_sayisi: 1, parasut_bagli: false } }), true)).toMatchObject({ tamam: 2, toplam: 4 });
  });
});

describe("no order-like sentence in the Command Centre cards", () => {
  it("states what moves the figure, never an imperative", () => {
    const source = readFileSync("src/components/ui/cross-agent-intelligence.tsx", "utf8");
    const lines = source.split("\n").filter((l) => /^\s+recommendation: "/.test(l));
    expect(lines.length).toBeGreaterThan(0);
    for (const line of lines) {
      expect(line).not.toMatch(/ertele\b|odaklan\b|devreye al\b|gözden geçir\b|incele\b|önceliklendir\b|hızlandır\b|koy\b|başlat\b|Shift spend|pause /i);
    }
  });
});
