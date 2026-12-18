/**
 * The upload screen: a refused upload says why (the plan's quota sentence, without a list of formats), and a file of
 * a type the screen does not accept is turned away out loud.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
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
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), useSearchParams: () => new URLSearchParams("client=c-1") }));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true, reason: null }) }));
vi.mock("@/components/upload/MultiBatchUpload", () => ({ MultiBatchUpload: () => null }));
vi.mock("@/components/demo/QuickDemoBanner", () => ({ QuickDemoBanner: () => null }));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn().mockResolvedValue({ data: { clients: [] } }) } }));
vi.mock("@/lib/api/cfo", () => ({ getJobStatus: vi.fn() }));
const yuklemeHakki = vi.fn();
vi.mock("@/lib/api/veri", () => ({ yuklemeHakki: () => yuklemeHakki() }));

import UploadPage from "@/app/(dashboard)/upload/page";

const QUOTA = "Aylık dosya yükleme limitiniz doldu (3/3, paket: Ücretsiz). Kota 1 Ocak tarihinde yenilenir. Planınızı değiştirmek için sizi davet eden kişiyle iletişime geçin.";

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{<UploadPage />}</QueryClientProvider>);
}

const fileInput = () => document.querySelector('input[type="file"]') as HTMLInputElement;
const file = (name: string) => new File(["a,b\n1,2\n"], name, { type: "text/plain" });

/** A refusal as a thenable: the spy library re-throws a rejected native promise as an unhandled rejection. */
const refuseWith = (error: Error) => { state.fail = error; };

beforeEach(() => {
  validateAndUpload.mockReset();
  yuklemeHakki.mockReset();
  yuklemeHakki.mockResolvedValue({ limit: 3, used: 2, left: 1, resetsOn: "1 Ocak 2027", supportContact: null });
});

describe("upload screen", () => {
  it("says what is left of the month where the file is chosen", async () => {
    renderPage();
    expect((await screen.findByTestId("upload-allowance")).textContent).toBe(
      "Bu ay 3 yüklemeden 2 tanesi kullanıldı; 1 hak kaldı. 1 Ocak 2027 tarihinde yenilenir.",
    );
  });

  it("a full month says when it renews and who to ask, without inventing an address", async () => {
    yuklemeHakki.mockResolvedValue({ limit: 3, used: 3, left: 0, resetsOn: "1 Ocak 2027", supportContact: null });
    renderPage();
    const note = await screen.findByTestId("upload-allowance");
    expect(note.textContent).toContain("Bu ay 3 yüklemenin hepsi kullanıldı; yeni dosya eklenemez. 1 Ocak 2027 tarihinde yenilenir.");
    expect(note.textContent).toContain("Planınızı değiştirmek için sizi davet eden kişiyle iletişime geçin.");
    expect(note.querySelector("a")).toBeNull();
  });

  it("a configured support contact is a link (mail and phone)", async () => {
    yuklemeHakki.mockResolvedValue({ limit: 3, used: 3, left: 0, resetsOn: "1 Ocak 2027", supportContact: "+90 212 555 01 02" });
    renderPage();
    expect((await screen.findByRole("link", { name: "+90 212 555 01 02" })).getAttribute("href")).toBe("tel:+902125550102");
  });

  it("no note at all on a plan without a limit", async () => {
    yuklemeHakki.mockResolvedValue({ limit: -1, used: 4, left: null, resetsOn: "1 Ocak 2027", supportContact: null });
    renderPage();
    await waitFor(() => expect(yuklemeHakki).toHaveBeenCalled());
    expect(screen.queryByTestId("upload-allowance")).toBeNull();
  });

  it("shows the quota sentence on a 402, and no list of formats", async () => {
    refuseWith(Object.assign(new Error(QUOTA), { status: 402 }));
    renderPage();
    await act(async () => { fireEvent.change(fileInput(), { target: { files: [file("ekstre.csv")] } }); });
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("limitiniz doldu (3/3");
    expect(alert.textContent).toContain("sizi davet eden kişiyle iletişime geçin");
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
