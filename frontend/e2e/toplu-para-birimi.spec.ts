import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { API, bearer, login, loginInBrowser, register } from "./support/api";
import { E2E_NOW } from "./support/fixtures";

/**
 * Bulk currency choice for a text PDF that shows two accounts and names no currency, end to end in a real browser:
 * upload of the PDF (one door) → its rows are held → the card on the held-rows page → one currency for one block →
 * those rows leave the queue and the other block's stay → the answer is taken back → the rows are asked again.
 *
 * The PDF comes from the backend's own fixture generator (support/pdf_statement.py); nothing is written to the database.
 * E2E_SCREENSHOT_DIR (optional) saves the three states as screenshots of the real page.
 */

// A unique name per run without the wall clock (the journey dates everything by E2E_NOW, support/fixtures.ts).
const EMAIL = `toplu.${E2E_NOW.getTime()}.${randomUUID().slice(0, 8)}@example.com`;
const screen = (page: Page) => page.locator("main").last();

const S: { token?: string; jobId?: string; pdf?: string } = {};

async function shot(page: Page, name: string) {
  const dir = process.env.E2E_SCREENSHOT_DIR;
  if (!dir) return;
  mkdirSync(dir, { recursive: true });
  await page.screenshot({ path: path.join(dir, `${name}.png`), fullPage: true });
}

/** What the company's ledger counts, per currency: the answer is what changes it, nothing before. */
async function counted(request: Parameters<typeof login>[0]): Promise<{ currency: string; rows: number }[]> {
  const res = await request.get(`${API}/ledger/summary`, { headers: bearer(S.token as string) });
  expect(res.status()).toBe(200);
  return ((await res.json()).data.currency_totals as { currency: string; rows: number }[]).map((c) => ({ currency: c.currency, rows: c.rows }));
}

test.describe.configure({ mode: "serial" });

test.describe("Bulk currency choice (text PDF, two accounts)", () => {
  test("1. a company uploads the PDF through the upload door; its rows wait, nothing is counted", async ({ page, request }, testInfo) => {
    await register(request, EMAIL, "Toplu Sahibi");
    const first = await login(request, EMAIL);
    await request.post(`${API}/org/create`, { headers: bearer(first.token), data: { name: "Çift Hesap A.Ş." } });
    S.token = (await login(request, EMAIL)).token;

    S.pdf = testInfo.outputPath("iki-hesapli-ekstre.pdf");
    execFileSync(process.env.E2E_PYTHON ?? "python", [path.join("e2e", "support", "pdf_statement.py"), S.pdf], { cwd: path.resolve(__dirname, "..") });

    await loginInBrowser(page, EMAIL);
    await page.goto("/baglan");
    await page.locator('input[type="file"]').first().setInputFiles({ name: "iki-hesapli-ekstre.pdf", mimeType: "application/pdf", buffer: readFileSync(S.pdf) });
    const confirm = page.getByRole("button", { name: "Onayla ve yükle" });
    const added = page.getByText("Analiz başlatıldı.").first();
    await expect(confirm.or(added)).toBeVisible({ timeout: 90_000 });
    if (await confirm.isVisible()) await confirm.click();
    await expect(added).toBeVisible({ timeout: 90_000 });

    const jobs = async () => (await (await request.get(`${API}/jobs`, { headers: bearer(S.token as string) })).json()).data as { job_id: string; status: string }[];
    await expect.poll(async () => (await jobs())[0]?.status, { timeout: 120_000 }).toBe("awaiting_review");
    S.jobId = (await jobs())[0].job_id;
    expect(await counted(request)).toEqual([]); // held rows count for nothing
  });

  test("2. the held-rows page offers one choice per account block and applies nothing by itself", async ({ page, request }) => {
    await loginInBrowser(page, EMAIL);
    await page.goto("/bekleyen-kayitlar");
    const card = page.getByTestId("currency-groups-card");
    await expect(card).toBeVisible({ timeout: 60_000 });
    await expect(card.getByText(/iki-hesapli-ekstre\.pdf dosyası birden çok hesap içeriyor/)).toBeVisible();
    await expect(page.getByTestId("currency-group-1")).toContainText("1. bölüm: IBAN: TR330006100519786457841326");
    await expect(page.getByTestId("currency-group-1")).toContainText("8 satır");
    await expect(page.getByTestId("currency-group-2")).toContainText("2. bölüm: IBAN: TR320010009999901234567890");
    await expect(page.getByTestId("currency-group-2")).toContainText("4 satır");
    // Nothing is pre-selected, the button cannot be pressed before a currency is chosen, and the ledger still counts nothing.
    await expect(page.getByTestId("currency-group-1").getByLabel("Bu bölümün para birimi")).toHaveValue("");
    await expect(page.getByTestId("currency-group-1").getByRole("button", { name: /^Evet/ })).toBeDisabled();
    expect(await counted(request)).toEqual([]);
    await expect(screen(page).locator("li", { hasText: "Kira ödemesi" })).toHaveCount(1);
    await shot(page, "1-kart-secim-bekliyor");
  });

  test("3. one currency for block 1: its 8 rows leave the queue, block 2 keeps waiting, the figures do not move yet; the answer is taken back", async ({ page, request }) => {
    await loginInBrowser(page, EMAIL);
    await page.goto("/bekleyen-kayitlar");
    const block1 = page.getByTestId("currency-group-1");
    await expect(block1).toBeVisible({ timeout: 60_000 });
    await block1.getByLabel("Bu bölümün para birimi").selectOption("USD");
    await block1.getByRole("button", { name: "Evet, 8 satırın hepsi USD" }).click();

    const done = page.getByTestId("currency-group-done");
    // Not "kabul edildi": the figures have not moved, and the screen says so (4 rows of block 2 still wait).
    await expect(done).toContainText("8 satır için USD seçiminiz kaydedildi. Tutarlar henüz değişmedi", { timeout: 60_000 });
    await expect(done).toContainText("yanıt bekleyen 4 satır daha var");
    await expect(done).not.toContainText("kabul edildi");
    await expect(page.getByTestId("currency-group-1")).toHaveCount(0);
    await expect(page.getByTestId("currency-group-2")).toBeVisible();
    await expect(screen(page).locator("li", { hasText: "Kira ödemesi" })).toHaveCount(0);
    await expect(screen(page).locator("li", { hasText: "Export payment ACME FAKE INC" })).toHaveCount(1);
    // The ledger takes a file in whole: while block 2 still waits, the figures do not move yet.
    expect(await counted(request)).toEqual([]);
    await shot(page, "2-blok-1-yanitlandi");

    // Taken back from the page that made the answer: all 8 rows are asked again, the ledger counts nothing.
    await done.getByRole("button", { name: "Geri al" }).click();
    await expect(screen(page).getByText("Cevap geri alındı; satırlar yeniden soruluyor.")).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId("currency-group-1")).toBeVisible();
    await expect(page.getByTestId("currency-group-2")).toBeVisible();
    await expect(screen(page).locator("li", { hasText: "Kira ödemesi" })).toHaveCount(1);
    expect(await counted(request)).toEqual([]);
    await shot(page, "3-geri-alindi");
  });

  test("4. both blocks answered, each with its own currency: the figures hold two currencies, never added together", async ({ page, request }) => {
    await loginInBrowser(page, EMAIL);
    await page.goto("/bekleyen-kayitlar");
    const block1 = page.getByTestId("currency-group-1");
    await expect(block1).toBeVisible({ timeout: 60_000 });
    await block1.getByLabel("Bu bölümün para birimi").selectOption("USD");
    await block1.getByRole("button", { name: "Evet, 8 satırın hepsi USD" }).click();
    await expect(page.getByTestId("currency-group-done")).toContainText("8 satır için USD seçiminiz kaydedildi", { timeout: 60_000 });
    const block2 = page.getByTestId("currency-group-2");
    await block2.getByLabel("Bu bölümün para birimi").selectOption("EUR");
    await block2.getByRole("button", { name: "Evet, 4 satırın hepsi EUR" }).click();
    await expect(page.getByTestId("currency-group-done")).toContainText("4 satır EUR olarak kabul edildi; tutarlara işlendi.", { timeout: 60_000 });
    await expect(page.getByTestId("currency-groups-card")).toHaveCount(0);
    await expect.poll(async () => (await counted(request)).sort((a, b) => a.currency.localeCompare(b.currency)), { timeout: 60_000 }).toEqual([
      { currency: "EUR", rows: 4 },
      { currency: "USD", rows: 8 },
    ]);
    await shot(page, "4-iki-blok-iki-para-birimi");
  });
});
