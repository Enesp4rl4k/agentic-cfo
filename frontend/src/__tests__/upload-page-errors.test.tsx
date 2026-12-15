/**
 * The upload screen: a refused upload says why (the plan's quota sentence, without a list of formats), and a file of
 * a type the screen does not accept is turned away out loud.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { state } = vi.hoisted(() => ({ state: { fail: null as Error | null, calls: 0, result: {} as Record<string, unknown> } }));
const validateAndUpload = {
  mockReset: () => { state.fail = null; state.calls = 0; state.result = {}; },
  get calls() { return state.calls; },
};
vi.mock("@/lib/api/data_quality", () => ({
  validateAndUpload: async () => { state.calls += 1; if (state.fail) throw state.fail; return state.result; },
  acceptColumnMapping: vi.fn(),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), useSearchParams: () => new URLSearchParams("") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true, reason: null }) }));
vi.mock("@/components/upload/MultiBatchUpload", () => ({ MultiBatchUpload: () => null }));
vi.mock("@/components/demo/QuickDemoBanner", () => ({ QuickDemoBanner: () => null }));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn() } }));
vi.mock("@/lib/api/cfo", () => ({ getJobStatus: vi.fn() }));

import UploadPage from "@/app/(dashboard)/upload/page";

const QUOTA = "Aylık dosya yükleme limitiniz doldu (3/3, paket: Ücretsiz). Kota 1 Ocak tarihinde yenilenir. Ek kota için platform yöneticinizle iletişime geçin.";

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{<UploadPage />}</QueryClientProvider>);
}

const fileInput = () => document.querySelector('input[type="file"]') as HTMLInputElement;
const file = (name: string) => new File(["a,b\n1,2\n"], name, { type: "text/plain" });

/** A refusal as a thenable: the spy library re-throws a rejected native promise as an unhandled rejection. */
const refuseWith = (error: Error) => { state.fail = error; };

beforeEach(() => validateAndUpload.mockReset());

describe("upload screen", () => {
  it("shows the quota sentence on a 402, and no list of formats", async () => {
    refuseWith(Object.assign(new Error(QUOTA), { status: 402 }));
    renderPage();
    await act(async () => { fireEvent.change(fileInput(), { target: { files: [file("ekstre.csv")] } }); });
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("limitiniz doldu (3/3");
    expect(alert.textContent).toContain("platform yöneticinizle iletişime geçin");
    expect(alert.textContent).not.toMatch(/Desteklenen formatlar|İstek hatası/);
  });

  it("still lists the formats when the refusal is about the file", async () => {
    refuseWith(Object.assign(new Error("Dosya okunamadı."), { status: 400 }));
    renderPage();
    await act(async () => { fireEvent.change(fileInput(), { target: { files: [file("ekstre.csv")] } }); });
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Desteklenen formatlar");
  });

  it("turns a .txt file away with a message that names the accepted formats, and uploads nothing", async () => {
    renderPage();
    const zone = screen.getByRole("button", { name: /Dosya bırakın|CSV dosyası seçmek/ });
    fireEvent.drop(zone, { dataTransfer: { files: [file("notlar.txt")] } });
    const msg = await screen.findByRole("alert");
    expect(msg.textContent).toContain("notlar.txt");
    expect(msg.textContent).toContain(".csv, .xlsx, .xls, .pdf, .xml");
    expect(validateAndUpload.calls).toBe(0);
  });

  const review = (encoding: string) => ({
    validation: {
      health_score: 55, health_label: "fair", row_count: 3, column_count: 2, encoding, delimiter: ";", columns: [],
      row_issues: [], column_mapping: {}, summary: "Dosya okundu", recommendations: [], score_breakdown: {},
      error_count: 0, warning_count: 0,
    },
    job_id: null, started: false, blocked_reason: null,
  });

  it("the file-check report says 'Harfler sorunsuz okundu' for UTF-8 and keeps the technical encoding name in the tooltip only", async () => {
    state.result = review("utf-8");
    renderPage();
    await act(async () => { fireEvent.change(fileInput(), { target: { files: [file("ekstre.csv")] } }); });
    const region = await screen.findByRole("region", { name: "Dosya kontrol raporu" });
    expect(region.textContent).toContain("Harfler sorunsuz okundu");
    expect(region.textContent).not.toContain("Karakter kodlaması");
    expect(region.textContent).not.toContain("utf-8");
    expect(screen.getByText("Harfler sorunsuz okundu")).toHaveAttribute("title", "Karakter kodlaması: utf-8");
  });

  it("does not claim 'sorunsuz' for a file that is not UTF-8", async () => {
    state.result = review("cp1254");
    renderPage();
    await act(async () => { fireEvent.change(fileInput(), { target: { files: [file("ekstre.csv")] } }); });
    const region = await screen.findByRole("region", { name: "Dosya kontrol raporu" });
    expect(region.textContent).toContain("Harfler okundu; dosyayı UTF-8 olarak kaydetmek daha güvenli");
    expect(region.textContent).not.toContain("sorunsuz");
  });
});
