/**
 * Verilerimi Bağla — what a person sees after dropping files.
 *
 * The API is mocked with the shapes backend/tests/test_ingest.py pins, so
 * this checks the page's side of the contract: what was added and where it
 * goes, and that an ambiguous file asks and is re-sent with the choice.
 */
import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

const veriEkle = vi.fn();
const veriOnizle = vi.fn();
const yuklemeHakki = vi.fn();
vi.mock("@/lib/api/veri", () => ({
  veriTurleri: vi.fn().mockResolvedValue([
    { tur: "headcount", alan: "chro", etiket: "Personel listesi" },
    { tur: "policies", alan: "compliance", etiket: "Şirket politikaları" },
    { tur: "bank_statement", alan: "cfo", etiket: "Banka ekstresi / hesap hareketleri" },
    { tur: "open_items", alan: "cfo", etiket: "Açık fatura / cari vade listesi" },
  ]),
  veriEkle: (...args: unknown[]) => veriEkle(...args),
  veriOnizle: (...args: unknown[]) => veriOnizle(...args),
  yuklemeHakki: () => yuklemeHakki(),
  epostaAdresi: vi.fn().mockResolvedValue({ acik: true, adres: "veri+abc123def456@veri.example.com",
                                           nasil: ["Ekstre e-postalarını bu adrese iletin."] }),
  epostaAdresiYenile: vi.fn(),
  gelenEpostalar: vi.fn().mockResolvedValue([
    { id: "m1", alindi: "2024-02-01T09:00:00Z", gonderen: "ekstre@banka.example", konu: "Ocak ekstresi",
      dosyalar: [{ dosya: "ekstre.xlsx", durum: "eklendi", etiket: "Banka ekstresi", sayfa: "/cfo" },
                 { dosya: "ekstre.xlsx", durum: "onceden_alindi" }] },
  ]),
}));

const listJobs = vi.fn();
vi.mock("@/lib/api/cfo", () => ({ listJobs: (...args: unknown[]) => listJobs(...args), getJobStatus: vi.fn().mockResolvedValue({ ingest: null }) }));

const setActiveCFOJob = vi.fn();
vi.mock("@/store/companyContext", () => ({
  useCompanyContextStore: () => ({ setActiveCFOJob }),
}));

// The page renders through useI18n, which resolves the org locale to pick the
// message tree — these assertions pin the Turkish copy of a tr-TR org.
vi.mock("@/hooks/useOrgSettings", () => ({
  useOrgSettings: () => ({
    org: { org_id: "org1", name: "Test Org", locale: "tr-TR", base_currency: "TRY" },
    loading: false,
    error: null,
    refresh: () => {},
    hasTrPack: true,
    baseCurrency: "TRY",
    locale: "tr-TR",
  }),
}));

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) =>
    React.createElement("a", { href, ...rest }, children),
}));

import BaglanPage from "@/app/(dashboard)/baglan/page";
import { clientError } from "./dashboard-mocks";

const tanima = (over: Record<string, unknown>) => ({
  durum: "kesin", tur: null, alan: null, etiket: null, adaylar: [], satir_sayisi: 0,
  sayfa: null, ozet: "", sutunlar: [], ...over,
});

function drop(files: File[]) {
  fireEvent.drop(screen.getByRole("button", { name: /dosya bırakın/i }), { dataTransfer: { files } });
}

describe("Verilerimi Bağla", () => {
  beforeEach(() => {
    veriEkle.mockReset();
    // By default the preview has nothing to show for a file: it goes straight on, as before.
    veriOnizle.mockReset();
    veriOnizle.mockImplementation(async (files: File[]) => ({
      dosyalar: files.map((f) => ({ dosya: f.name, durum: "dogrudan", tanima: tanima({}) })),
    }));
    yuklemeHakki.mockReset();
    yuklemeHakki.mockResolvedValue({ limit: 3, used: 2, left: 1, resetsOn: "1 Ocak 2027", supportContact: null });
    setActiveCFOJob.mockReset();
    listJobs.mockReset();
    listJobs.mockResolvedValue([]);
  });
  afterEach(() => vi.unstubAllEnvs());

  it("shows what each file was recognised as and links the page it feeds", async () => {
    // /chro is a legacy dashboard: it is linked only while NEXT_PUBLIC_LEGACY_DASHBOARDS is on (lib/legacy-dashboards).
    vi.stubEnv("NEXT_PUBLIC_LEGACY_DASHBOARDS", "true");
    veriEkle.mockResolvedValue({
      job_id: "job-1",
      dosyalar: [
        { dosya: "personel.xlsx", durum: "eklendi", sayfa: "/chro", job_id: "job-1", mesaj: "Personel listesi eklendi.",
          tanima: tanima({ tur: "headcount", alan: "chro", etiket: "Personel listesi", satir_sayisi: 42,
                           adaylar: [{ tur: "headcount", alan: "chro", etiket: "Personel listesi",
                                       eslesen: { name: "Ad Soyad", salary: "Brüt Maaş" }, eksik: [] }] }) },
      ],
    });
    render(<BaglanPage />);
    drop([new File(["x"], "personel.xlsx")]);

    const kart = within((await screen.findByText("personel.xlsx")).closest("li") as HTMLElement);
    expect(kart.getByText("Personel listesi")).toBeInTheDocument();
    expect(kart.getByText(/42 kayıt/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Sayfaya git/ })).toHaveAttribute("href", "/chro");
    expect(setActiveCFOJob).toHaveBeenCalledWith("job-1");
    // No job id from this browser's storage is sent: it may be an earlier login's.
    expect(veriEkle.mock.calls[0][2]).toBeUndefined();

    fireEvent.click(screen.getByRole("button", { name: /Hangi sütunlar okundu/ }));
    expect(screen.getByText("Brüt Maaş")).toBeInTheDocument();
  });

  it("shows a mizan as read and checked but not added: no page link, no active job", async () => {
    const mesaj = "Mizan okundu: 7 hesap, borç 2.250.000,00 ₺ / alacak 2.250.000,00 ₺ (dengeli); deftere işlenmedi";
    veriEkle.mockResolvedValue({
      job_id: null,
      dosyalar: [{ dosya: "mizan.csv", durum: "onizleme", mesaj,
                   mizan: { hesap_sayisi: 7, dengeli: true, fark_kurus: 0, uyarilar: [] },
                   tanima: tanima({ tur: "trial_balance", alan: "cfo", etiket: "Mizan", satir_sayisi: 7 }) }],
    });
    render(<BaglanPage />);
    drop([new File(["x"], "mizan.csv")]);

    const kart = within((await screen.findByText("mizan.csv")).closest("li") as HTMLElement);
    expect(kart.getByText(/deftere işlenmedi/)).toBeInTheDocument();
    // Nothing was saved, so nothing claims it was: no "go to page", no job made active.
    expect(screen.queryByRole("link", { name: /Sayfaya git/ })).not.toBeInTheDocument();
    expect(setActiveCFOJob).not.toHaveBeenCalled();
  });

  it("does not link a legacy dashboard while the flag is off (the default)", async () => {
    veriEkle.mockResolvedValue({
      job_id: "job-1",
      dosyalar: [{ dosya: "personel.xlsx", durum: "eklendi", sayfa: "/chro", job_id: "job-1", mesaj: "Personel listesi eklendi.",
                   tanima: tanima({ tur: "headcount", alan: "chro", etiket: "Personel listesi", satir_sayisi: 42 }) }],
    });
    render(<BaglanPage />);
    drop([new File(["x"], "personel.xlsx")]);
    expect(await screen.findByText("personel.xlsx")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Sayfaya git/ })).not.toBeInTheDocument();
  });

  it("asks when a file fits two kinds, and re-sends it with the choice", async () => {
    vi.stubEnv("NEXT_PUBLIC_LEGACY_DASHBOARDS", "true"); // the chosen kind lands on /compliance, a legacy dashboard
    const aday = (tur: string, alan: string, etiket: string) => ({ tur, alan, etiket, eslesen: {}, eksik: [] });
    veriEkle.mockResolvedValueOnce({
      job_id: null,
      dosyalar: [{ dosya: "k.csv", durum: "secim_gerekli", mesaj: "Bu dosya birden fazla türe uyuyor.",
                   tanima: tanima({ durum: "belirsiz", adaylar: [aday("policies", "compliance", "Şirket politikaları"),
                                                               aday("findings", "audit", "Denetim bulguları")] }) }],
    });
    render(<BaglanPage />);
    const file = new File(["x"], "k.csv");
    drop([file]);

    expect(await screen.findByText("Bu dosya birden fazla türe uyuyor.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Sayfaya git/ })).not.toBeInTheDocument();

    veriEkle.mockResolvedValueOnce({
      job_id: "job-2",
      dosyalar: [{ dosya: "k.csv", durum: "eklendi", sayfa: "/compliance", mesaj: "Şirket politikaları eklendi.",
                   tanima: tanima({ tur: "policies", alan: "compliance", etiket: "Şirket politikaları" }) }],
    });
    fireEvent.change(screen.getByLabelText("Bu dosya:"), { target: { value: "policies" } });
    fireEvent.click(screen.getByRole("button", { name: "Bu türde ekle" }));

    await waitFor(() => expect(veriEkle).toHaveBeenCalledTimes(2));
    expect(veriEkle.mock.calls[1][0]).toEqual([file]);
    expect(veriEkle.mock.calls[1][1]).toEqual({ "k.csv": "policies" });
    expect(await screen.findByRole("link", { name: /Sayfaya git/ })).toHaveAttribute("href", "/compliance");
  });

  it("shows the mail address and what arrived through it", async () => {
    render(<BaglanPage />);
    expect(await screen.findByText("veri+abc123def456@veri.example.com")).toBeInTheDocument();
    expect(await screen.findByText("Ocak ekstresi")).toBeInTheDocument();
    expect(screen.getByText(/daha önce alınmış/)).toBeInTheDocument();
    // Renewal asks first: mail to the old address stops being accepted.
    fireEvent.click(screen.getByRole("button", { name: "Adresi yenile" }));
    expect(screen.getByText(/Eski adrese gelen posta artık alınmaz/)).toBeInTheDocument();
  });

  it("says in words why a file was refused", async () => {
    veriOnizle.mockResolvedValue({
      dosyalar: [{ dosya: "bozuk.xls", durum: "reddedildi",
                   mesaj: "Bu Excel dosyası okunamadı: bozuk ya da parolalı.", tanima: tanima({ durum: "taninmadi" }) }],
    });
    render(<BaglanPage />);
    drop([new File(["x"], "bozuk.xls")]);
    expect(await screen.findByText(/bozuk ya da parolalı/)).toBeInTheDocument();
    expect(veriEkle).not.toHaveBeenCalled();
  });

  it("when it did not understand a file, offers only the kinds a company owner knows and says what each needs", async () => {
    const ozet = "Bu dosyanın türünü anlayamadım. Dosyada gördüğüm başlıklar: Cari Unvan, Vade Tarihi, Tutar. "
      + "Okuyabildiğim dosyalar ve gerektirdikleri başlıklar: Açık fatura / cari vade listesi: Cari, Vade, Fatura No, Tarih.";
    veriOnizle.mockResolvedValue({
      dosyalar: [{ dosya: "liste.xlsx", durum: "taninmadi", mesaj: ozet, tanima: tanima({ durum: "taninmadi", ozet }) }],
    });
    render(<BaglanPage />);
    drop([new File(["x"], "liste.xlsx")]);
    expect(await screen.findByText(/Bu dosyanın türünü anlayamadım/)).toBeInTheDocument();
    const secenekler = within(await screen.findByLabelText("Bu dosya:")).getAllByRole("option").map((o) => o.textContent);
    expect(secenekler.join("|")).toMatch(/Banka ekstresi/);
    expect(secenekler.join("|")).toMatch(/Açık fatura/);
    expect(secenekler.join("|")).not.toMatch(/Personel|politikaları/);
  });

  it("lets the picker choose the documents a company holds, the legacy .xls and MT940 included", () => {
    const { container } = render(<BaglanPage />);
    const accept = (container.querySelector("input[type=file]") as HTMLInputElement).accept.split(",");
    expect(accept).toEqual(expect.arrayContaining([".xml", ".xlsx", ".xls", ".csv", ".pdf", ".sta", ".mt940"]));
  });

  describe("bank statement preview", () => {
    const onizleme = (over: Record<string, unknown> = {}) => ({
      imza: "a".repeat(64),
      bicim: { tur: "csv", kodlama: "cp1254", ayirici: ";", baslik_satiri: 7 },
      eslesme: { eslesen: [{ alan: "tarih", sutun: "İşlem Tarihi" }], tutulan: ["Dekont No"] },
      sayilar: { okunan: 7, kabul: 5, bekleyen: 2, tekrar: null, yeni: null, hesaplanamayan: 0, olasi_mukerrer: 0 },
      olasi_mukerrer: { adet: 0, satirlar: [] }, sutun_kararlari: [], bakiye_zinciri: null,
      atlanan: [{ neden: "ozet_satiri", adet: 2, ornekler: ["TOPLAM"] }],
      bekleyen: { sorunlar: [{ kod: "amount_unreadable", adet: 3, satirlar: [14, 27, 31] }], satirlar: [] },
      para: { kodlar: { TRY: 5 }, belirtilmemis_satir: 0, varsayilan_uygulanan: 0, taban_onayli: null, durum: "belirtilmis" },
      tarih_araligi: { ilk: "2026-02-03", son: "2026-02-09" },
      mutabakat: [{ durum: "tutmuyor", para: "TRY", acilis: "10000.00", hareket_toplami: "7996.94", kapanis: "18001.00",
                    fark: "4.06", beklenen_kapanis: "17996.94" }],
      ornek: [{ tarih: "2026-02-03", aciklama: "HAVALE", tutar_kurus: 1250000, yon: "income", para: "TRY", olasi_mukerrer: false }],
      uyarilar: [{ kod: "mutabakat_tutmuyor", params: {} }],
      onaylanabilir: true,
      ...over,
    });
    const sonuc = (over: Record<string, unknown> = {}) => ({
      dosya: "ekstre.csv", durum: "onizleme", tanima: tanima({ tur: "bank_statement", alan: "cfo" }), onizleme: onizleme(over),
    });

    it("shows what was read and saves nothing until the person confirms", async () => {
      veriOnizle.mockResolvedValue({ dosyalar: [sonuc()] });
      render(<BaglanPage />);
      drop([new File(["x"], "ekstre.csv")]);

      expect(await screen.findByText("Yüklemeden önce kontrol edin")).toBeInTheDocument();
      expect(screen.getByText(/3 satırda tutar okunamadı \(satır 14, 27, 31\)/)).toBeInTheDocument();
      expect(screen.getByText(/Fark: ₺4,06/)).toBeInTheDocument();      // a mismatch shows its difference, never fixed
      expect(screen.getByText(/2 toplam\/özet satırı/)).toBeInTheDocument();
      expect(screen.getByText(/Dekont No/)).toBeInTheDocument();       // an unrecognised column is kept, said so
      expect(veriEkle).not.toHaveBeenCalled();
    });

    it("sends the file with the preview's signature once confirmed", async () => {
      veriOnizle.mockResolvedValue({ dosyalar: [sonuc()] });
      veriEkle.mockResolvedValue({
        job_id: "job-9",
        dosyalar: [{ dosya: "ekstre.csv", durum: "eklendi", sayfa: "/cfo", tanima: tanima({ etiket: "Banka ekstresi", satir_sayisi: 5 }) }],
      });
      render(<BaglanPage />);
      drop([new File(["x"], "ekstre.csv")]);
      fireEvent.click(await screen.findByRole("button", { name: "Onayla ve yükle" }));

      await waitFor(() => expect(veriEkle).toHaveBeenCalledTimes(1));
      expect(veriEkle.mock.calls[0][3]).toEqual({ "ekstre.csv": "a".repeat(64) });
      await waitFor(() => expect(setActiveCFOJob).toHaveBeenCalledWith("job-9"));
      expect(screen.queryByText("Yüklemeden önce kontrol edin")).not.toBeInTheDocument();
    });

    it("keeps the preview's currency note on the result card once the file is added (rehearsal 5)", async () => {
      const para = { kodlar: {}, belirtilmemis_satir: 6, varsayilan_uygulanan: 6, taban_onayli: "TRY", durum: "varsayilan" };
      veriOnizle.mockResolvedValue({ dosyalar: [sonuc({ para })] });
      veriEkle.mockResolvedValue({
        job_id: "job-9",
        dosyalar: [{ dosya: "ekstre.csv", durum: "eklendi", sayfa: "/cfo", tanima: tanima({ etiket: "Banka ekstresi", satir_sayisi: 6 }) }],
      });
      render(<BaglanPage />);
      drop([new File(["x"], "ekstre.csv")]);
      fireEvent.click(await screen.findByRole("button", { name: "Onayla ve yükle" }));
      expect((await screen.findByTestId("ingest-currency-assumed")).textContent)
        .toContain("Dosyada para birimi yazmıyor; şirket para birimi TRY sayıldı (6 satır)");
    });

    it("shows no currency note when the file states its currency", async () => {
      veriOnizle.mockResolvedValue({ dosyalar: [sonuc()] });
      veriEkle.mockResolvedValue({
        job_id: "job-9",
        dosyalar: [{ dosya: "ekstre.csv", durum: "eklendi", sayfa: "/cfo", tanima: tanima({ etiket: "Banka ekstresi", satir_sayisi: 5 }) }],
      });
      render(<BaglanPage />);
      drop([new File(["x"], "ekstre.csv")]);
      fireEvent.click(await screen.findByRole("button", { name: "Onayla ve yükle" }));
      await waitFor(() => expect(veriEkle).toHaveBeenCalled());
      await screen.findByText("Banka ekstresi");
      expect(screen.queryByTestId("ingest-currency-assumed")).toBeNull();
    });

    it("drops the preview on cancel without saving anything", async () => {
      veriOnizle.mockResolvedValue({ dosyalar: [sonuc()] });
      render(<BaglanPage />);
      drop([new File(["x"], "ekstre.csv")]);
      fireEvent.click(await screen.findByRole("button", { name: "Vazgeç" }));
      expect(screen.queryByText("Yüklemeden önce kontrol edin")).not.toBeInTheDocument();
      expect(veriEkle).not.toHaveBeenCalled();
    });

    it("cannot be confirmed while rows are unaccounted for", async () => {
      veriOnizle.mockResolvedValue({ dosyalar: [sonuc({ onaylanabilir: false })] });
      render(<BaglanPage />);
      drop([new File(["x"], "ekstre.csv")]);
      expect(await screen.findByRole("button", { name: "Onayla ve yükle" })).toBeDisabled();
    });

    it("says the file changed when the server refuses the signature", async () => {
      veriOnizle.mockResolvedValue({ dosyalar: [sonuc()] });
      veriEkle.mockRejectedValue(clientError(409)); // as the shared client throws it: a status, no `.response`
      render(<BaglanPage />);
      drop([new File(["x"], "ekstre.csv")]);
      fireEvent.click(await screen.findByRole("button", { name: "Onayla ve yükle" }));
      expect(await screen.findByText(/değişmiş görünüyor/)).toBeInTheDocument();
    });
  });

  it("lists the latest uploads with the stage each reached, newest first", async () => {
    listJobs.mockResolvedValue([
      { job_id: "a", status: "completed", filename: "bordro_aralik.xlsx", created_at: "2026-11-12T09:00:00Z", completed_at: null },
      { job_id: "b", status: "awaiting_review", filename: "ekstre_kasim.csv", created_at: "2026-11-14T09:00:00Z", completed_at: null },
      { job_id: "c", status: "failed", filename: "bozuk.pdf", created_at: "2026-11-10T09:00:00Z", completed_at: null },
    ]);
    render(<BaglanPage />);
    const table = within(await screen.findByRole("table"));
    const rows = table.getAllByRole("row").slice(1).map((r) => r.textContent ?? "");
    expect(rows[0]).toContain("ekstre_kasim.csv");
    expect(rows[0]).toContain("Onay bekliyor");
    expect(rows[1]).toContain("bordro_aralik.xlsx");
    expect(rows[1]).toContain("Rotada");
    expect(rows[2]).toContain("Okunamadı");
  });

  it("says so when nothing was uploaded yet, and when the list cannot be read", async () => {
    render(<BaglanPage />);
    expect(await screen.findByText(/Henüz yüklenmiş belge yok/)).toBeInTheDocument();
  });

  it("does not claim an empty list when the list failed to load", async () => {
    listJobs.mockRejectedValue(new Error("down"));
    render(<BaglanPage />);
    expect(await screen.findByText("Son yüklemeler okunamadı.")).toBeInTheDocument();
    expect(screen.queryByText(/Henüz yüklenmiş belge yok/)).not.toBeInTheDocument();
  });

  it("ends with the weekly loop, this being the first step", async () => {
    render(<BaglanPage />);
    const loop = await screen.findByRole("contentinfo", { name: "Haftalık döngü" });
    expect(loop.querySelector("[aria-current='page']")?.textContent).toContain("Gözle");
    expect(within(loop).getAllByRole("link").map((a) => a.getAttribute("href"))).toEqual([
      "/nakit-radari", "/onay", "/reports",
    ]);
  });

  it("guard: the statement preview and the recent uploads carry no ISO date and no raw decimal amount", async () => {
    veriOnizle.mockResolvedValue({ dosyalar: [{
      dosya: "ekstre.csv", durum: "onizleme", tanima: tanima({ tur: "bank_statement", alan: "cfo" }),
      onizleme: {
        imza: "a".repeat(64), bicim: { tur: "csv", kodlama: "cp1254", ayirici: ";", baslik_satiri: 7 },
        eslesme: { eslesen: [], tutulan: [] }, sayilar: { okunan: 7, kabul: 7, bekleyen: 0, tekrar: null, yeni: null, hesaplanamayan: 0, olasi_mukerrer: 0 },
        olasi_mukerrer: { adet: 0, satirlar: [] }, sutun_kararlari: [], bakiye_zinciri: null,
        atlanan: [], bekleyen: { sorunlar: [], satirlar: [] },
        para: { kodlar: { TRY: 7 }, belirtilmemis_satir: 0, varsayilan_uygulanan: 0, taban_onayli: null, durum: "belirtilmis" },
        tarih_araligi: { ilk: "2026-02-03", son: "2026-02-09" },
        mutabakat: [{ durum: "tutmuyor", para: "TRY", acilis: "10000.00", hareket_toplami: "6995.94", kapanis: "16995.94", fark: "-6995.95", beklenen_kapanis: "16995.94" }],
        ornek: [{ tarih: "2026-02-03", aciklama: "HAVALE", tutar_kurus: 1250000, yon: "income", para: "TRY", olasi_mukerrer: false }],
        uyarilar: [], onaylanabilir: true,
      },
    }] });
    listJobs.mockResolvedValue([{ job_id: "a", status: "completed", filename: "x.xlsx", created_at: "2026-12-15T02:36:00", completed_at: null }]);
    render(<BaglanPage />);
    drop([new File(["x"], "ekstre.csv")]);
    expect(await screen.findByText("Yüklemeden önce kontrol edin")).toBeInTheDocument();
    expect(screen.getByText(/3 Şubat 2026 – 9 Şubat 2026/)).toBeInTheDocument();
    expect(screen.getByText(/açılış ₺10\.000,00 \+ hareketler ₺6\.995,94/)).toBeInTheDocument();
    // the recent uploads show the company's clock: 02:36 UTC is 05:36 in Istanbul
    expect(await screen.findByText(/05:36/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/\d{4}-\d{2}-\d{2}/);
    expect(document.body.textContent).not.toMatch(/\b\d+\.\d{2}\b(?!\d)/);
  });

  it("says what is left of the month's files before a file is picked", async () => {
    render(<BaglanPage />);
    expect((await screen.findByTestId("upload-allowance")).textContent).toBe(
      "Bu ay 3 yüklemeden 2 tanesi kullanıldı; 1 hak kaldı. 1 Ocak 2027 tarihinde yenilenir.",
    );
  });

  it("blocks before any file is read when the allowance is used up, and says what is true", async () => {
    yuklemeHakki.mockResolvedValue({ limit: 3, used: 3, left: 0, resetsOn: "1 Ocak 2027", supportContact: null });
    render(<BaglanPage />);
    const line = await screen.findByTestId("upload-allowance");
    expect(line.textContent).toContain("Bu ay 3 yüklemenin hepsi kullanıldı; yeni dosya eklenemez. 1 Ocak 2027 tarihinde yenilenir.");
    // no support contact is configured: no address is invented, the way forward is the person who invited you
    expect(line.textContent).toContain("Planınızı değiştirmek için sizi davet eden kişiyle iletişime geçin.");
    expect(line.textContent).not.toMatch(/@|platform yöneticinizle/);
    expect(screen.queryByRole("link", { name: /Faturalama/ })).toBeNull();
    drop([new File(["x"], "ekstre.csv")]);
    await new Promise((r) => setTimeout(r, 20));
    expect(veriOnizle).not.toHaveBeenCalled();
    expect(veriEkle).not.toHaveBeenCalled();
    // ... and the refusal is said out loud, not swallowed
    expect((await screen.findByRole("alert")).textContent).toBe("Bu ayki yükleme hakkınız doldu; dosya eklenmedi.");
  });

  it("with a support contact set, the full month shows it as a mailto link", async () => {
    yuklemeHakki.mockResolvedValue({ limit: 3, used: 3, left: 0, resetsOn: "1 Ocak 2027", supportContact: "destek@ornek.example" });
    render(<BaglanPage />);
    const link = await screen.findByRole("link", { name: "destek@ornek.example" });
    expect(link).toHaveAttribute("href", "mailto:destek@ornek.example");
    expect(screen.getByTestId("upload-allowance").textContent).not.toContain("davet eden kişiyle");
  });

  it("lists the cash kinds in plain view and folds the other kinds away, saying what they feed", async () => {
    render(<BaglanPage />);
    const folded = (await screen.findByText("Diğer dosya türleri")).closest("details") as HTMLElement;
    expect(folded).not.toHaveAttribute("open");
    expect(within(folded).getByText("Personel listesi")).toBeInTheDocument();
    expect(within(folded).getByText("Şirket politikaları")).toBeInTheDocument();
    expect(within(folded).getByText(/yalnızca Deneysel menüsündeki ekranları besler/)).toBeInTheDocument();
    expect(within(folded).queryByText("Açık fatura / cari vade listesi")).toBeNull();
    expect(screen.getByText("Açık fatura / cari vade listesi").closest("details")).toBeNull();
    expect(screen.getByText("Banka ekstresi / hesap hareketleri").closest("details")).toBeNull();
    // the page's own promise matches the product: bank statement and open invoices, not payroll or ad panels
    expect(document.body.textContent).not.toMatch(/bordro|reklam paneli/);
  });

  it("says nothing about a limit when the plan has none", async () => {
    yuklemeHakki.mockResolvedValue({ limit: -1, used: 40, left: null, resetsOn: "1 Ocak 2027", supportContact: null });
    render(<BaglanPage />);
    await waitFor(() => expect(yuklemeHakki).toHaveBeenCalled());
    expect(screen.queryByTestId("upload-allowance")).toBeNull();
  });
});
