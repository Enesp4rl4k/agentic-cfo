/**
 * Müşavir aylık paketi — preview before download.
 *
 * The API is mocked with the shapes backend/tests/test_musavir_paketi.py pins. Checked: nothing is asked before a
 * month is chosen and the preview button is asked for it, the preview shows each sheet with its row count (an empty
 * sheet says so in words, not as zero rows) and the missing list, the download is offered only after the preview and
 * saves the file, a server refusal (a month too large) is shown as given, and an empty missing list does not claim
 * that nothing is missing.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { renderWithQuery } from "./dashboard-mocks";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/lib/api/client", () => ({
  apiClient: { get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) },
}));

import { MusavirPaketi } from "@/components/smmm/MusavirPaketi";

const NOW = new Date(2026, 10, 25); // 25 November 2026

const onizleme = (over: Record<string, unknown> = {}) => ({
  data: {
    data: {
      ay: "2026-10",
      olusturuldu: "2026-11-25T10:00:00+00:00",
      sirket: "Yıldız Tekstil",
      donem_kapali: false,
      sabit_cumle: "Bu çalışma kitabındaki rakamlar Tiphys'te kayıtlı olduğu hâliyle verilmiştir; beyanname değildir ve vergi hesabı yerine geçmez.",
      sayfalar: [
        { ad: "Banka hareketleri", baslik: "b", satir_sayisi: 12, dayanak: "d", tarih_araligi: "t", bos: false, bos_mesaj: null },
        { ad: "Çek-senet", baslik: "c", satir_sayisi: 0, dayanak: "d", tarih_araligi: "t", bos: true, bos_mesaj: "Bu ay için kayıtlı çek ya da senet yok." },
      ],
      eksikler: [
        { kategori: "banka", baslik: "Ana hesap: ay sonu bakiyesi bilinmiyor", aciklama: "Ekstre ay sonuna uzanmıyor.", sayi: null, para_birimi: "USD", sayfa: "Banka özeti", soru: "Ay sonu bakiyesi nedir?" },
      ],
      ...over,
    },
  },
});

async function previewOf(month: string) {
  fireEvent.change(screen.getByLabelText("Ay"), { target: { value: month } });
  fireEvent.click(screen.getByRole("button", { name: "Paketi önizle" }));
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("MusavirPaketi", () => {
  it("asks for nothing until a month is chosen, then previews it", async () => {
    get.mockResolvedValue(onizleme());
    renderWithQuery(<MusavirPaketi now={NOW} />);
    expect(get).not.toHaveBeenCalledWith("/musavir-paketi/onizleme", expect.anything());
    expect(screen.queryByRole("button", { name: "Excel dosyasını indir" })).not.toBeInTheDocument();
    await previewOf("2026-10");
    expect(await screen.findByText("Ana hesap: ay sonu bakiyesi bilinmiyor")).toBeInTheDocument();
    expect(get).toHaveBeenCalledWith("/musavir-paketi/onizleme", { params: { ay: "2026-10" } });
    expect(screen.getByText("12 satır", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("Bu ay kapatılmamış.")).toBeInTheDocument();
  });

  it("says an empty sheet is empty in words, and shows the question to ask", async () => {
    get.mockResolvedValue(onizleme());
    renderWithQuery(<MusavirPaketi now={NOW} />);
    await previewOf("2026-10");
    expect(await screen.findByText("Bu ay için kayıtlı çek ya da senet yok.")).toBeInTheDocument();
    expect(screen.getByText("Satır yok", { exact: false })).toBeInTheDocument();
    expect(screen.queryByText("0 satır", { exact: false })).not.toBeInTheDocument();
    expect(screen.getByText("Sorulacak ya da yapılacak: Ay sonu bakiyesi nedir?")).toBeInTheDocument();
    expect(screen.getByText(/beyanname değildir/)).toBeInTheDocument();
  });

  it("downloads the workbook after the preview", async () => {
    get.mockResolvedValue(onizleme());
    post.mockResolvedValue({ data: new Uint8Array([1, 2, 3]) });
    const create = vi.fn(() => "blob:x");
    const revoke = vi.fn();
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    renderWithQuery(<MusavirPaketi now={NOW} />);
    await previewOf("2026-10");
    fireEvent.click(await screen.findByRole("button", { name: "Excel dosyasını indir" }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    expect(post).toHaveBeenCalledWith("/musavir-paketi/indir", { ay: "2026-10" }, { responseType: "blob" });
    expect(create).toHaveBeenCalled();
    expect(revoke).toHaveBeenCalled();
  });

  it("shows the server's own sentence when the month is refused", async () => {
    get.mockRejectedValue(Object.assign(new Error("Bu ay 20.000 banka hareketinden fazlasını içeriyor; paket bu büyüklükte hazırlanamaz."), { status: 413 }));
    renderWithQuery(<MusavirPaketi now={NOW} />);
    await previewOf("2026-10");
    expect(await screen.findByRole("alert")).toHaveTextContent("hazırlanamaz");
    expect(screen.queryByRole("button", { name: "Excel dosyasını indir" })).not.toBeInTheDocument();
  });

  it("uses our wording for a failure the server does not explain", async () => {
    get.mockRejectedValue(new Error("Network Error"));
    renderWithQuery(<MusavirPaketi now={NOW} />);
    await previewOf("2026-09");
    expect(await screen.findByRole("alert")).toHaveTextContent("Paket hazırlanamadı.");
  });

  it("does not claim the month is complete when no gap is listed", async () => {
    get.mockResolvedValue(onizleme({ eksikler: [], donem_kapali: true }));
    renderWithQuery(<MusavirPaketi now={NOW} />);
    await previewOf("2026-10");
    expect(await screen.findByText(/hiçbir şeyin eksik olmadığı anlamına gelmez/)).toBeInTheDocument();
    expect(screen.getByText("Bu ay mali müşavir tarafından kapatılmış.")).toBeInTheDocument();
  });
});
