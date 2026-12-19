/**
 * "Toplu ekle" on /cek-senet: paste, preview with a status per row, fix and re-check, untick, add the ticked rows.
 * Nothing is written before the last button; a row that is not whole cannot be ticked; a possible duplicate starts unticked.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const previewBulkText = vi.fn();
const previewBulkRows = vi.fn();
const previewBulkFile = vi.fn();
const writeBulk = vi.fn();
const downloadBulkTemplate = vi.fn();
vi.mock("@/lib/api/cek-senet-toplu", () => ({
  previewBulkText: (...a: unknown[]) => previewBulkText(...a),
  previewBulkRows: (...a: unknown[]) => previewBulkRows(...a),
  previewBulkFile: (...a: unknown[]) => previewBulkFile(...a),
  writeBulk: (...a: unknown[]) => writeBulk(...a),
  downloadBulkTemplate: (...a: unknown[]) => downloadBulkTemplate(...a),
}));

import { BulkAdd } from "@/components/cek-senet/BulkAdd";
import { canTick, recheckedRows, startRows, toRowIn } from "@/lib/cek-senet-toplu";
import type { BulkRow } from "@/lib/api/cek-senet-toplu";

const fields = (over: Record<string, string> = {}) => ({
  instrument: "çek", direction: "verdiğimiz", counterparty: "Acme", amount: "100", currency: "EUR", due: "31.12.2030", bank: "", number: "", ...over,
});
const row = (no: number, status: BulkRow["status"], over: Partial<BulkRow> = {}): BulkRow => ({
  row_no: no, fields: fields({ counterparty: `Cari ${no}` }), status, messages: [], duplicate_of: null,
  selected: status === "ok", allow_duplicate: false, ...over,
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><BulkAdd /></QueryClientProvider>);
}
async function readRows(rows: BulkRow[]) {
  previewBulkText.mockResolvedValue({ rows, max_rows: 500 });
  fireEvent.click(screen.getByText("Toplu ekle"));
  fireEvent.change(screen.getByLabelText(/Excel'den yapıştırın/), { target: { value: "Tür\tYön\nçek\tverdiğimiz" } });
  fireEvent.click(screen.getByText("Önizle"));
  await screen.findByText(/satır seçili/);
}

beforeEach(() => {
  for (const f of [previewBulkText, previewBulkRows, previewBulkFile, writeBulk, downloadBulkTemplate]) f.mockReset();
});

describe("Toplu ekle", () => {
  it("shows each row's status in words, ticks only the ready ones and never ticks a row that is not whole", async () => {
    show();
    await readRows([
      row(2, "ok"),
      row(3, "missing", { messages: ["Eksik alan: para birimi."] }),
      row(4, "unreadable", { messages: ["Tutar sayı olarak okunamadı; 1.250,50 gibi yazın (kuruş en çok iki hane)."] }),
      row(5, "possible_duplicate", { messages: ["Mükerrer olabilir: aynı karşı taraf, tutar ve vadeyle kayıtlı bir çek/senet var."] }),
    ]);
    expect(screen.getByText("1 satır seçili · 2 satırda sorun var · 1 satır mükerrer olabilir")).toBeTruthy();
    expect(screen.getByText("Eksik alan: para birimi.")).toBeTruthy();
    expect(screen.getByText(/Tutar sayı olarak okunamadı/)).toBeTruthy();
    const tick = (n: number) => screen.getByLabelText(`${n}. satırı ekle`) as HTMLInputElement;
    expect([tick(2).checked, tick(3).checked, tick(4).checked, tick(5).checked]).toEqual([true, false, false, false]);
    expect([tick(2).disabled, tick(3).disabled, tick(4).disabled, tick(5).disabled]).toEqual([false, true, true, false]);
    expect(writeBulk).not.toHaveBeenCalled();   // the preview wrote nothing
  });

  it("adds exactly the ticked rows, and a ticked possible duplicate is sent as let through", async () => {
    show();
    await readRows([row(2, "ok"), row(3, "ok"), row(4, "possible_duplicate")]);
    fireEvent.click(screen.getByLabelText("3. satırı ekle"));   // untick one
    fireEvent.click(screen.getByLabelText("4. satırı ekle"));   // let the duplicate through
    writeBulk.mockResolvedValue({ count: 2, ids: ["a", "b"] });
    fireEvent.click(screen.getByText("Seçili 2 satırı ekle"));
    await waitFor(() => expect(writeBulk).toHaveBeenCalledTimes(1));
    const sent = writeBulk.mock.calls[0][0] as { row_no: number; allow_duplicate: boolean }[];
    expect(sent.map((r) => [r.row_no, r.allow_duplicate])).toEqual([[2, false], [4, true]]);
    expect(await screen.findByText(/2 çek\/senet eklendi\. Sizin girdiğiniz bilgi olarak saklandı/)).toBeTruthy();
  });

  it("the result state has exactly one Kapat button", async () => {
    show();
    await readRows([row(2, "ok")]);
    writeBulk.mockResolvedValue({ count: 1, ids: ["a"] });
    fireEvent.click(screen.getByText("Seçili 1 satırı ekle"));
    await screen.findByText(/1 çek\/senet eklendi/);
    expect(screen.getAllByRole("button", { name: "Kapat" })).toHaveLength(1);
  });

  it("a corrected cell must be checked again before adding, and the server's new status replaces the old one", async () => {
    show();
    await readRows([row(2, "missing", { fields: fields({ currency: "" }), messages: ["Eksik alan: para birimi."] })]);
    fireEvent.change(screen.getByLabelText("Para birimi (2)"), { target: { value: "EUR" } });
    expect(screen.getByText(/eklemeden önce yeniden kontrol edin/)).toBeTruthy();
    expect((screen.getByText(/Seçili \d+ satırı ekle/) as HTMLButtonElement).disabled).toBe(true);
    previewBulkRows.mockResolvedValue({ rows: [row(2, "ok", { fields: fields({ currency: "EUR" }) })], max_rows: 500 });
    fireEvent.click(screen.getByText("Düzeltmeleri yeniden kontrol et"));
    await waitFor(() => expect(screen.getByText("1 satır seçili · 0 satırda sorun var · 0 satır mükerrer olabilir")).toBeTruthy());
    expect((previewBulkRows.mock.calls[0][0] as { currency: string }[])[0].currency).toBe("EUR");
    expect((screen.getByText("Seçili 1 satırı ekle") as HTMLButtonElement).disabled).toBe(false);
  });

  it("says why when the file or the add is refused, and shows no row as added", async () => {
    show();
    fireEvent.click(screen.getByText("Toplu ekle"));
    fireEvent.change(screen.getByLabelText(/Excel'den yapıştırın/), { target: { value: "x" } });
    previewBulkText.mockRejectedValueOnce({ response: { data: { error: "Bir seferde en çok 500 satır eklenebilir; dosyayı bölüp parça parça yükleyin. Hiçbir satır okunmadı." } } });
    fireEvent.click(screen.getByText("Önizle"));
    expect(await screen.findByText(/en çok 500 satır eklenebilir/)).toBeTruthy();

    previewBulkText.mockResolvedValue({ rows: [row(2, "ok")], max_rows: 500 });
    fireEvent.click(screen.getByText("Önizle"));
    await screen.findByText(/satır seçili/);
    writeBulk.mockRejectedValue({ response: { data: { error: "3. satır eklenemedi: Cari adı gerekli. Hiçbir satır eklenmedi." } } });
    fireEvent.click(screen.getByText("Seçili 1 satırı ekle"));
    expect(await screen.findByText(/Hiçbir satır eklenmedi/)).toBeTruthy();
    expect(screen.queryByText(/çek\/senet eklendi/)).toBeNull();
  });

  it("offers the template in both formats", async () => {
    show();
    fireEvent.click(screen.getByText("Toplu ekle"));
    downloadBulkTemplate.mockResolvedValue(undefined);
    fireEvent.click(screen.getByText("Boş şablonu indir (Excel)"));
    await waitFor(() => expect((screen.getByText("Boş şablonu indir (CSV)") as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByText("Boş şablonu indir (CSV)"));
    await waitFor(() => expect(downloadBulkTemplate).toHaveBeenCalledTimes(2));
    expect(downloadBulkTemplate.mock.calls.map((c) => c[0])).toEqual(["xlsx", "csv"]);
  });
});

describe("row helpers", () => {
  it("keeps a tick only while the row stays tickable and sends a ticked duplicate as allowed", () => {
    expect(canTick("ok") && canTick("possible_duplicate") && !canTick("missing") && !canTick("unreadable")).toBe(true);
    const before = startRows([row(2, "ok"), row(3, "ok")]);
    const after = recheckedRows(before, [row(2, "unreadable"), row(3, "possible_duplicate", { selected: false })]);
    expect(after.map((r) => r.ticked)).toEqual([false, true]);
    // A row that was not whole and now is gets the server's suggestion.
    const fixed = recheckedRows(startRows([row(2, "missing")]), [row(2, "ok"), ]);
    expect(fixed[0].ticked).toBe(true);
    expect(toRowIn(after[1])).toMatchObject({ row_no: 3, allow_duplicate: true, counterparty: "Cari 3" });
  });
});
