import { expect, test, type APIRequestContext, type Browser, type BrowserContext, type Page } from "@playwright/test";
import { API, API_WITH_MODEL, PASSWORD, acceptInvite, acceptNoticePrompt, noteSignIns, bearer, login, loginInBrowser, probe, register, type OutboxRow } from "./support/api";
import { E2E_NOW, OPENING_BALANCE_TL, bankStatement, bankStatementWithoutCurrency, cashShortStatement, invoiceList, iso, tr } from "./support/fixtures";

/**
 * The pilot's core flow as one story, told in order, in a real browser against the real stack.
 *
 * Every step asserts what a person can read: the screen's own sentences, and the dates and
 * amounts of the documents uploaded. Where the product does not do what the brief asks, the step
 * is a `test.fixme` with the reason, written as the test that should pass once it does.
 */

const stamp = Date.now();
const OWNER = `sahip.${stamp}@example.com`;
const ACCOUNTANT = `musavir.${stamp}@example.com`;
const ANALYST = `analist.${stamp}@example.com`;
const VIEWER = `izleyici.${stamp}@example.com`;
const COMPANY = "Deniz Tekstil A.Ş.";

const bank = bankStatement();
const invoices = invoiceList();
const asOf = tr(bank.asOf); // "19.11.2026": how the setup page writes the statement date
const asOfLong = bank.asOf.toLocaleDateString("tr-TR", { day: "numeric", month: "long" }); // "19 Kasım"
const todayLong = E2E_NOW.toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" });

const S: {
  bankJob?: string;
  jobs?: string[];
  ownerToken?: string;
  ownerId?: string;
  ownerOrg?: string | null;
  accountantId?: string;
  accountantInviteToken?: string;
  briefingId?: string;
  para?: { email: string; token: string; jobId: string };
} = {};

/** A browser context whose clock starts at the journey's simulated instant (E2E_NOW) and runs from there. */
async function simulatedContext(browser: Browser): Promise<BrowserContext> {
  const ctx = await browser.newContext({ locale: "tr-TR", timezoneId: "Europe/Istanbul" });
  await ctx.clock.install({ time: E2E_NOW });
  return ctx;
}

async function inNewContext<T>(browser: Browser, email: string, body: (page: Page) => Promise<T>): Promise<T> {
  const ctx = await simulatedContext(browser);
  const page = await ctx.newPage();
  try {
    await loginInBrowser(page, email);
    return await body(page);
  } finally {
    await ctx.close();
  }
}

/** The owner invites someone on the workspace screen, as a person does; returns the token from the e-mail. */
async function inviteOnScreen(browser: Browser, email: string, role: "smmm" | "analyst" | "viewer"): Promise<string> {
  await inNewContext(browser, OWNER, async (page) => {
    await page.goto("/settings/workspace");
    // The role form, not the accountant card (which has an e-mail field too, but no role to choose).
    const form = page.locator("form").filter({ has: page.locator('input[type="email"]') }).filter({ has: page.locator("select") });
    await form.locator('input[type="email"]').fill(email);
    await form.locator("select").selectOption(role);
    await form.getByRole("button").click();
    await expect(page.getByText(email).first()).toBeVisible({ timeout: 30_000 });
  });
  // The API only e-mails the token (there is no mail server here), so it is read from the database.
  const { token } = probe<{ token: string | null }>("invite-token", email);
  expect(token, "the invitation exists").toBeTruthy();
  return token as string;
}

/**
 * A colleague joins: the owner invites them on the workspace screen, they register, and they accept
 * with the token from the invitation e-mail.
 */
async function addColleague(browser: Browser, request: APIRequestContext, email: string, role: "analyst" | "viewer", fullName: string) {
  const token = await inviteOnScreen(browser, email, role);
  await register(request, email, fullName);
  expect((await acceptInvite(request, token, fullName)).status()).toBe(201);
}

/** The invitation link of the e-mail, opened in a browser with no session. */
async function openInvitation(browser: Browser, token: string): Promise<{ page: Page; close: () => Promise<void> }> {
  const ctx = await simulatedContext(browser);
  const page = await ctx.newPage();
  const res = await page.goto(`/auth/accept-invite?token=${token}`);
  expect(res?.status(), "the page the e-mail links to exists").toBe(200);
  return { page, close: () => ctx.close() };
}

/** The page's own content (the layout nests two <main> elements; the inner one is the page). */
const screen = (page: Page) => page.locator("main").last();

test.describe.configure({ mode: "serial" });

// The browser's clock is the journey's simulated one, as the APIs' are (fixtures.ts E2E_NOW).
test.beforeEach(async ({ context }) => {
  await context.clock.install({ time: E2E_NOW });
});

test.describe("Pilot flow", () => {
  test("1. a new owner registers and creates a company", async ({ page }) => {
    await page.goto("/auth/register");
    await page.locator("#fullName").fill("Ayşe Sahibi");
    await page.locator("#email").fill(OWNER);
    await page.locator("#password").fill(PASSWORD);
    await page.getByRole("button", { name: /devam/i }).first().click();
    await page.locator("#orgName").fill(COMPANY);
    await page.getByRole("button", { name: /şirketi oluştur/i }).click();
    await page.waitForURL(/\/baslangic/, { timeout: 60_000 });
    noteSignIns(3); // the screen signs in, asks for a token, and signs in again
    // The app stays closed until the current privacy notice is accepted: the prompt names the version and links the text.
    await expect(page.getByRole("dialog").getByText(/^Sürüm /).first()).toBeVisible({ timeout: 60_000 });
    await expect(screen(page).getByRole("heading", { name: "Başlangıç" })).toHaveCount(0);
    await acceptNoticePrompt(page, OWNER);
    await expect(screen(page).getByRole("heading", { name: "Başlangıç" })).toBeVisible();
  });

  test("2. the setup page lists the steps and says there is no proven opening balance yet", async ({ page }) => {
    await loginInBrowser(page, OWNER);
    await page.goto("/baslangic");
    const main = screen(page);
    await expect(main.getByText("Gerekli 4 adımdan 1'i tamam; beşinci adım isteğe bağlı, sayıya girmez")).toBeVisible({ timeout: 60_000 });
    await expect(main.getByText("Firma bilgisi")).toBeVisible();
    await expect(main.getByText(COMPANY)).toBeVisible();
    await expect(main.getByText("Veri", { exact: true })).toBeVisible();
    await expect(main.getByText("İlk analiziniz", { exact: true })).toBeVisible();
    await expect(main.getByText("Nakit radarının başlangıç bakiyesi")).toBeVisible();
    // No statement yet: the radar step promises nothing and shows no amount.
    await expect(main.getByText("Radar, banka ekstrenizin kapanış bakiyesinden başlar; tahminle başlamaz.")).toBeVisible();
    await expect(main.getByText("İlk analiziniz bitince burada görünür.")).toBeVisible();
    await expect(main.getByText(/tarihinde ₺/)).toHaveCount(0);
  });

  test("3. the owner uploads the bank statement and the invoice list through the one upload door", async ({ page, request }) => {
    await loginInBrowser(page, OWNER);
    for (const file of [bank, invoices]) {
      // The old address leads to the one door; the menu has no second upload entry.
      await page.goto("/upload");
      await page.waitForURL(/\/baglan/, { timeout: 30_000 });
      await page.locator('input[type="file"]').first().setInputFiles({ name: file.name, mimeType: file.mimeType, buffer: file.buffer });
      // A bank statement is read and shown back first; the person confirms it. A list is added at once.
      const confirm = page.getByRole("button", { name: "Onayla ve yükle" });
      const added = page.getByText("Analiz başlatıldı.").first();
      await expect(confirm.or(added)).toBeVisible({ timeout: 90_000 });
      if (await confirm.isVisible()) await confirm.click();
      await expect(added).toBeVisible({ timeout: 90_000 });
    }
    const owner = await login(request, OWNER);
    const list = async () =>
      ((await (await request.get(`${API}/jobs`, { headers: bearer(owner.token) })).json()).data as { job_id: string; created_at: string }[])
        .sort((x, y) => x.created_at.localeCompare(y.created_at));
    await expect.poll(async () => (await list()).length, { timeout: 60_000 }).toBeGreaterThanOrEqual(2);
    const jobs = (await list()).map((j) => j.job_id);
    S.bankJob = jobs[0];
    S.jobs = jobs;
  });

  test("3b. an ordinary statement is not held: the setup page shows its balance with no approval asked", async ({ page }) => {
    // The statement (6 rows, balances that chain, a negative month in it) used to be held for approval
    // because the forecast counted its cash from zero and called a company with ₺116.500 in the bank
    // "one month from running out". The balance is proven; nothing here is a decision for a person.
    await loginInBrowser(page, OWNER);
    await page.goto("/baslangic");
    const main = screen(page);
    // The page refreshes by itself while the analyses run, then shows what became of each.
    await expect(main.getByText("Kurulum tamam")).toBeVisible({ timeout: 150_000 });
    await expect(main.getByText("2 analiz tamamlandı")).toBeVisible();
    await expect(main.getByText(`${asOf} tarihinde ₺116.500`)).toBeVisible();
    await expect(main.getByText(/onayınızı bekliyor/)).toHaveCount(0);
    await expect(main.getByText(/En zayıf halka/)).toHaveCount(0);
    await expect(main.getByText("Kanıtlanmış banka bakiyesi yok")).toHaveCount(0);
  });

  test("3c. both analyses completed without any decision: nothing waits, and the radar starts from the statement's balance", async ({ page, request }) => {
    const owner = await login(request, OWNER);
    S.ownerToken = owner.token;
    S.ownerId = owner.userId;
    S.ownerOrg = owner.orgId;
    const status = async (job: string) =>
      (await (await request.get(`${API}/analysis/${job}`, { headers: bearer(owner.token) })).json()).data.status as string;
    const jobs = S.jobs as string[];
    await expect.poll(async () => (await Promise.all(jobs.map(status))).join(","), { timeout: 180_000, intervals: [3_000] }).toBe("completed,completed");

    // No decision is asked for, and the radar needs no approval to know the opening cash.
    await loginInBrowser(page, OWNER);
    await page.goto("/onay");
    await expect(screen(page).getByText("Şu an kararını bekleyen bir analiz, kayıt, eşleşme ya da öneri yok.")).toBeVisible({ timeout: 60_000 });
    const radar = await (await request.get(`${API}/ledger/cash-radar`, { headers: bearer(owner.token) })).json();
    expect(radar.data.starting_cash_cents).toBe(11_650_000);
    expect(radar.data.starting_cash_as_of).toBe(iso(bank.asOf));
    // One statement is one account: nothing is in doubt, so no question is asked.
    expect(radar.data.account_questions).toEqual([]);

    // The forecast starts from that balance and says so, with the months it averaged: a MEASURED runway.
    // The statement's three whole months (+38.000, -42.000, -12.000) average a 5.333,33 burn against
    // 116.500: about 21,8 months. It starts on the 2nd of its first month, which the sentence admits.
    await page.goto(`/forecast?job=${S.bankJob}`);
    const sentence = new RegExp(
      `${asOfLong} \\d{4} ekstresindeki bakiyeye göre kasa ₺116\\.500,00; .+ ₺38\\.000,00, .+ -₺42\\.000,00, .+ -₺12\\.000,00 → ` +
        "ortalama aylık net nakit çıkışı ₺5\\.333,33\\. Bu hızla nakit yaklaşık 21,8 ay yeter\\. " +
        ".+ ayının ilk 1 günü için işlem yok; ay tam sayıldı \\(varsayım\\)",
    );
    await expect(screen(page).getByText(sentence)).toBeVisible({ timeout: 60_000 });
    await expect(screen(page).getByText(/yalnızca 1 ay/)).toHaveCount(0);
  });

  test("3d. a statement with a real integrity problem (no currency) is held, and the owner finds it on the approvals screen", async ({ page, request }) => {
    // A statement without a currency column is held whole (every row waits for a person): that is a
    // question the owner can answer on this upload, unlike a forecast's opinion of the future.
    const email = `para.${stamp}@example.com`;
    await register(request, email, "Para Sahibi");
    const first = await login(request, email);
    await request.post(`${API}/org/create`, { headers: bearer(first.token), data: { name: "Para Birimsiz A.Ş." } });
    const owner = await login(request, email);
    const file = bankStatementWithoutCurrency();
    const up = await request.post(`${API}/upload`, {
      headers: bearer(owner.token),
      multipart: { file: { name: file.name, mimeType: file.mimeType, buffer: file.buffer } },
    });
    const jobId = (await up.json()).data.job_id;
    S.para = { email, token: owner.token, jobId };
    await expect.poll(async () => (await (await request.get(`${API}/analysis/${jobId}`, { headers: bearer(owner.token) })).json()).data.status, { timeout: 120_000 }).toBe("awaiting_review");

    await loginInBrowser(page, email);
    // Before any decision the radar has no start, and the setup page says why in the right words.
    await page.goto("/baslangic");
    const main = screen(page);
    await expect(main.getByText("Ekstreniz onayınızı bekliyor")).toBeVisible({ timeout: 60_000 });
    await expect(main.getByText("1 analiz satırlarının yanıtını bekliyor")).toBeVisible();
    await expect(main.getByText(/Dosyadaki 6 satırın hepsi bir kişinin kararını bekliyor/)).toBeVisible(); // why, in the run's own facts
    await expect(main.getByText(/bakiye sütunu yok/)).toHaveCount(0);
    await expect(main.getByText("Kurulum tamam")).toHaveCount(0);

    // One click from the setup page to the approvals screen, which lists the held analysis.
    await main.getByRole("link", { name: "Onay bekleyenleri aç" }).first().click();
    await page.waitForURL(/\/onay/);
    const approvals = screen(page);
    // The six rows that wait for the currency are decisions too, so the total is more than the one analysis.
    await expect(approvals.getByText(/karar sizi bekliyor/)).toBeVisible({ timeout: 60_000 });
    await expect(approvals.getByRole("heading", { name: "Ayrıca onay istemeyen 1 analiz" })).toBeVisible();
    await expect(approvals.getByText("banka-ekstresi-para-birimsiz.csv")).toBeVisible();
    await expect(approvals.getByText(/kapanış bakiyesinden başlar/)).toBeVisible();
  });

  test("3e. after the owner confirms the currency (the last row completes the run), the radar starts from the statement's balance", async ({ page, request }) => {
    // The balances chain, but the proof was read only from rows already booked (none), so after the
    // owner confirmed TRY and approved, the setup page said "Kanıtlanmış banka bakiyesi yok" and the
    // radar had no starting cash.
    const para = S.para as { email: string; token: string; jobId: string };
    await loginInBrowser(page, para.email);

    // The company currency, on the held-rows screen (which releases the rows that waited only for it).
    await page.goto("/bekleyen-kayitlar");
    await page.locator("#base-currency-select").selectOption("TRY");
    await page.getByRole("button", { name: "Para birimini onayla", exact: true }).click();
    await expect(page.locator("#base-currency-select")).toHaveCount(0, { timeout: 30_000 });

    // Releasing the last row completes the run: no second approval is asked (the decision is recorded below).
    await page.goto("/onay");
    await expect(screen(page).getByText(/karar sizi bekliyor/)).toHaveCount(0, { timeout: 60_000 });
    await expect(screen(page).getByRole("heading", { name: /Onayınızı bekleyen|Ayrıca onay istemeyen/ })).toHaveCount(0);

    await page.goto("/nakit-radari");
    await expect(screen(page).getByText("Başlangıç nakdi")).toBeVisible({ timeout: 60_000 });
    await expect(screen(page).getByText(`₺${OPENING_BALANCE_TL.split(",")[0]}`).first()).toBeVisible();
    await expect(screen(page).getByText(asOfLong).first()).toBeVisible();

    // The feedback button is on the page and a note reaches the API with this page's path.
    const feedbackPost = page.waitForResponse((r) => r.url().endsWith("/pilot/feedback") && r.request().method() === "POST");
    await page.getByTestId("feedback-open").click();
    await page.getByRole("dialog").getByRole("textbox").first().fill("Radar anlasilir.");
    await page.getByRole("dialog").getByRole("button", { name: "Gönder" }).click();
    const sent = await feedbackPost;
    expect(sent.status()).toBe(201);
    expect(sent.request().postDataJSON()).toMatchObject({ page_context: "/nakit-radari", comment: "Radar anlasilir." });
    await expect(page.getByRole("dialog").getByText("Teşekkürler, notunuz bize ulaştı.")).toBeVisible();
    await page.keyboard.press("Escape");

    const radar = await (await request.get(`${API}/ledger/cash-radar`, { headers: bearer(para.token) })).json();
    expect(radar.data.starting_cash_cents).toBe(11_650_000);
    expect(radar.data.starting_cash_as_of).toBe(iso(bank.asOf));

    // The approval is on record: who, when, and why the run had been held.
    const records = await request.get(`${API}/decision-records?kind=held_run_release&limit=10`, { headers: bearer(para.token) });
    const { data } = await records.json();
    expect(data).toHaveLength(1);
    expect(data[0]).toMatchObject({ decided_via: "human", outcome: "approved", target_id: para.jobId });
  });

  test("3f. a company that really is short of cash is told so, with the inputs, and its books are not held", async ({ request }) => {
    // 100.000 opening, -30.000 a month for three whole months, 9.000 left: a third of a month at that pace.
    const email = `kisa.${stamp}@example.com`;
    await register(request, email, "Kısa Nakit Sahibi");
    const first = await login(request, email);
    await request.post(`${API}/org/create`, { headers: bearer(first.token), data: { name: "Kısa Nakit A.Ş." } });
    const owner = await login(request, email);
    const file = cashShortStatement();
    const up = await request.post(`${API}/upload`, {
      headers: bearer(owner.token),
      multipart: { file: { name: file.name, mimeType: file.mimeType, buffer: file.buffer } },
    });
    const jobId = (await up.json()).data.job_id;
    // Bad news is shown, never a reason to wait for an approval.
    await expect.poll(async () => (await (await request.get(`${API}/analysis/${jobId}`, { headers: bearer(owner.token) })).json()).data.status, { timeout: 120_000 }).toBe("completed");
    // "completed" is the analysis; the company ledger (what the briefing and the radar read) takes this upload a moment
    // later. The status says when: `ledger_pending` is true until the rows are in. Asking the briefing before then
    // reads the company without this file ("insufficient_history"), which is what an earlier run of this step caught.
    await expect.poll(async () => (await (await request.get(`${API}/analysis/${jobId}`, { headers: bearer(owner.token) })).json()).data.ledger_pending, { timeout: 60_000 }).toBe(false);

    const dashboard = await (await request.get(`${API}/dashboard/${jobId}`, { headers: bearer(owner.token) })).json();
    const { runway, alerts } = dashboard.data.forecast;
    expect(runway.status).toBe("computed");
    expect(runway.level).toBe("critical");
    expect(runway.opening_cash_cents).toBe(900_000);
    expect(runway.avg_monthly_net_cents).toBe(-3_000_000);
    expect(runway.months).toHaveLength(3);
    const critical = alerts.filter((a: { level: string }) => a.level === "critical");
    expect(critical).toHaveLength(1);
    expect(critical[0].message).toContain("₺9.000,00");
    expect(critical[0].message).toContain("ortalama aylık net nakit çıkışı ₺30.000,00");
    expect(critical[0].message).toContain("1 aydan az (yaklaşık 9 gün)");
    expect(critical[0].message).toContain("(varsayım)");

    // The Monday briefing says it too, and first: the same measured runway, not a second computation.
    const briefing = (await (await request.get(`${API}/briefing/monday`, { headers: bearer(owner.token) })).json()).data;
    expect(briefing.runway_status).toBe("computed");
    expect(briefing.runway_level).toBe("critical");
    expect(briefing.runway_months).toBe(0.3);
    expect(briefing.full_text.startsWith("KRİTİK: Nakit pisti 1 aydan az (yaklaşık 9 gün)")).toBe(true);
    const radar = (await (await request.get(`${API}/ledger/cash-radar`, { headers: bearer(owner.token) })).json()).data;
    expect(radar.runway.level).toBe("critical");
    expect(radar.runway.runway_months).toBe(0.3);
  });

  test("4. the setup page now shows the proven opening balance with its date", async ({ page }) => {
    await loginInBrowser(page, OWNER);
    await page.goto("/baslangic");
    const main = screen(page);
    await expect(main.getByText("Kurulum tamam")).toBeVisible({ timeout: 60_000 });
    await expect(main.getByText("2 analiz tamamlandı")).toBeVisible();
    await expect(main.getByText(`${asOf} tarihinde ₺116.500`)).toBeVisible();
  });

  test("5. the cash radar starts from the statement balance, names its date, lists known items and marks estimates", async ({ page }) => {
    await loginInBrowser(page, OWNER);
    await page.goto("/nakit-radari");
    const main = screen(page);
    await expect(main.getByText("Başlangıç nakdi")).toBeVisible({ timeout: 60_000 });
    await expect(main.getByText(`₺${OPENING_BALANCE_TL.split(",")[0]}`).first()).toBeVisible();
    await expect(main.getByText(asOfLong).first()).toBeVisible();
    // A known item: the open receivable from the invoice list, in the week it falls due.
    await expect(main.getByText(/Mavi Tekstil Ltd/).first()).toBeVisible();
    // Estimated rows (rent seen in three months, projected forward) carry the "tahmini" tag.
    await expect(main.getByRole("button", { name: /tahmini/i }).first()).toBeVisible();
    // The summary carries the measured runway: 116.500 over the three whole months' 5.333,33 burn, with
    // its basis sentence, and the assumption (the statement starts on the 2nd) marked beside the number.
    await expect(main.getByTestId("runway-value")).toHaveText("21,8 ay");
    await expect(main.getByTestId("runway-text")).toContainText(
      new RegExp(`${asOfLong} \\d{4} ekstresindeki bakiyeye göre kasa ₺116\\.500,00`),
    );
    await expect(main.getByTestId("runway-text")).toContainText("Bu hızla nakit yaklaşık 21,8 ay yeter.");
    await expect(main.getByTestId("runway-assumed")).toBeVisible();
    await expect(main.getByTestId("identity-uncertain")).toHaveCount(0);
  });

  test("6. the Monday briefing answers the week and names the date of the data", async ({ page }) => {
    await loginInBrowser(page, OWNER);
    await page.goto("/bulten");
    const main = screen(page);
    await expect(main.getByText(/bu haftanın cevabı/i)).toBeVisible({ timeout: 60_000 });
    await expect(main.getByText(new RegExp(`${asOfLong} ekstresine göre`)).first()).toBeVisible();
    await expect(main.getByText(`${asOfLong} ekstresine göre kasa`)).toBeVisible();
    // The stat card, exactly: the runway line below also writes the balance, so a substring would match twice.
    await expect(main.getByText(/^₺116\.500(,00)?$/)).toBeVisible();
    await expect(main.getByText(/Tahsilat takibi — Mavi Tekstil Ltd/)).toBeVisible();
    // The runway is in the briefing, from the same computation as the forecast and the radar.
    await expect(main.getByTestId("runway-value")).toHaveText("21,8 ay");
    await expect(main.getByTestId("runway-text")).toContainText("Nakit pisti yaklaşık 21,8 ay");
    await expect(main.getByTestId("runway-text")).toContainText("ortalama net çıkışı ₺5.333,33/ay");
    await expect(main.getByTestId("runway-assumed")).toBeVisible();
  });

  test("7. the owner corrects a transaction's category and the ledger summary follows", async ({ page }) => {
    await loginInBrowser(page, OWNER);
    const expenseOnCard = async () => {
      await page.goto("/command-center");
      const label = page.getByText("Gider", { exact: true }).first();
      await expect(label).toBeVisible({ timeout: 60_000 });
      const text = await label.locator("xpath=following-sibling::dd[1]").innerText();
      return Number(text.replace(/[^\d,]/g, "").replace(",", ".")) || 0;
    };
    const before = await expenseOnCard();
    expect(before).toBeGreaterThan(30_000);

    await page.goto(`/transactions?job=${S.bankJob}`);
    const row = page.locator("tr", { hasText: "Personel maaş ödemesi" });
    await expect(row).toBeVisible({ timeout: 60_000 });
    // The category names are translated; the test addresses the category by its code, not its label.
    const trigger = row.getByTestId("category-trigger");
    await expect(trigger).toHaveAttribute("data-category", "salary");
    await trigger.click();
    await page.getByTestId("category-listbox").getByTestId("category-option-transfer").click();
    await expect(page.getByTestId("category-updated-toast")).toBeVisible();
    await expect(trigger).toHaveAttribute("data-category", "transfer");

    // The salary payment (30.000) is now a transfer between the company's own accounts: not an expense.
    await expect.poll(expenseOnCard, { timeout: 60_000 }).toBe(before - 30_000);
  });

  test("8. an accountant (SMMM) is invited on the workspace screen and joins through the link in the e-mail", async ({ browser, request }) => {
    const owner = { orgId: S.ownerOrg };
    const token = await inviteOnScreen(browser, ACCOUNTANT, "smmm");
    S.accountantInviteToken = token;

    // The accountant has no account yet: the page names the company and the role, and asks for a name and a password.
    const { page, close } = await openInvitation(browser, token);
    try {
      await expect(page.getByText(`${COMPANY} şirketine Mali müşavir olarak davet edildiniz.`)).toBeVisible({ timeout: 60_000 });
      await expect(page.getByText(`Davet ${ACCOUNTANT} adresi içindir.`)).toBeVisible();
      await page.locator("#fullName").fill("Murat Müşavir");
      await page.locator("#password").fill(PASSWORD);
      await page.getByRole("button", { name: "Hesap oluştur ve katıl" }).click();
      await page.waitForURL(/\/(bu-hafta|nakit-radari|baslangic)/, { timeout: 60_000 });
      noteSignIns(1);
      await acceptNoticePrompt(page, ACCOUNTANT);
    } finally {
      await close();
    }

    const smmm = await login(request, ACCOUNTANT);
    expect(smmm.role).toBe("smmm");
    expect(smmm.orgId).toBe(owner.orgId);
    S.accountantId = smmm.userId;
  });

  test("9. the Monday job runs: the owner's e-mail is held for the accountant, and the owner can see that", async ({ page }) => {
    probe("monday-tick");
    const rows = probe<OutboxRow[]>("outbox", OWNER);
    expect(rows).toHaveLength(1);
    expect(rows[0].source).toBe("monday_briefing");
    expect(rows[0].status).toBe("held");
    S.briefingId = rows[0].source_ref;

    await loginInBrowser(page, OWNER);
    await page.goto("/bulten");
    await expect(screen(page).getByText("Bülten e-postası")).toBeVisible({ timeout: 60_000 });
    await expect(screen(page).getByText(/E-posta mali müşavirinin onayını bekliyor/)).toBeVisible();
    // The owner cannot release it: there is no button.
    await expect(screen(page).getByRole("button", { name: "E-postayı serbest bırak" })).toHaveCount(0);
  });

  test("10. a colleague (analyst) proposes moving a payment date; it waits for the owner", async ({ browser, request }) => {
    await addColleague(browser, request, ANALYST, "analyst", "Aslı Analist");
    await inNewContext(browser, ANALYST, async (page) => {
      await page.goto("/takvim");
      await expect(page.getByText("Yeşil Ambalaj AŞ").first()).toBeVisible({ timeout: 60_000 });
      await page.getByRole("button", { name: "Yeşil Ambalaj AŞ: 1 hafta ötele" }).click();
      await expect(page.getByText("1 ödeme taşındı")).toBeVisible();
      await page.getByRole("button", { name: "Yeşil Ambalaj AŞ: Onaya gönder" }).click();
      await expect(page.getByText("Öneri onaya gönderildi. Onaylanana kadar rota eski tarihle hesaplanır.")).toBeVisible();
    });
  });

  test("11. the accountant sees the held briefing and releases it; the outbox holds it with the data date", async ({ browser }) => {
    await inNewContext(browser, ACCOUNTANT, async (page) => {
      await page.goto("/bulten");
      await expect(screen(page).getByText(/Bu haftanın e-postası sizin onayınızı bekliyor/)).toBeVisible({ timeout: 60_000 });
      await screen(page).getByRole("button", { name: "E-postayı serbest bırak" }).click();
      await page.getByRole("button", { name: "Evet, gönder" }).click();
      await expect(screen(page).getByText("Onaylandı, e-posta gönderiliyor.")).toBeVisible({ timeout: 30_000 });
    });
    const [mail] = probe<OutboxRow[]>("outbox", OWNER);
    expect(mail.status).toBe("pending"); // released, waiting for the mail worker: nothing was delivered anywhere
    expect(mail.subject).toMatch(/^Tiphys Pazartesi bülteni — \d{1,2} \p{L}+ \d{4}$/u);
    expect(mail.body).toContain(`${todayLong} tarihli verilere göre`);
    expect(mail.body).toContain("₺");
    expect(mail.body).toContain("Nakit pisti yaklaşık 21,8 ay"); // the runway is in the e-mail, through the same outbox
  });

  test("12. a viewer is invited from the workspace page; the viewer sees only the promised pages and cannot read the transactions, correct a category or release the briefing", async ({ browser, request }) => {
    await addColleague(browser, request, VIEWER, "viewer", "İlker İzleyici");
    const viewer = await login(request, VIEWER);
    expect(viewer.role).toBe("viewer");

    await inNewContext(browser, VIEWER, async (page) => {
      // The week and the briefing are what the invitation promises: they render, labelled read-only.
      await page.goto("/bu-hafta");
      await expect(page.getByText(/Salt okunur erişim/)).toBeVisible({ timeout: 60_000 });
      await page.goto("/bulten");
      await expect(page.getByText(/bu haftanın cevabı/i)).toBeVisible({ timeout: 60_000 });
      await expect(page.getByText(/Salt okunur erişim/)).toBeVisible();
      // Briefing: the viewer has no release button, and the server refuses a direct attempt (below).
      await expect(page.getByRole("button", { name: "E-postayı serbest bırak" })).toHaveCount(0);
    });

    // The transactions are not on a viewer's read allowlist: the list is refused, so the row (and its category
    // editor) is never shown. The server is the gate, so it is asserted on the API.
    const owner = bearer(S.ownerToken as string);
    const listed = await request.get(`${API}/analysis/${S.bankJob}/transactions?limit=2000`, { headers: owner });
    expect(listed.status()).toBe(200);
    const target = (await listed.json()).data.transactions.find((t: { description?: string }) => t.description === "Danışmanlık geliri - Kara Holding");
    expect(target, "the owner reads the transaction").toBeTruthy();
    expect((await request.get(`${API}/analysis/${S.bankJob}/transactions`, { headers: bearer(viewer.token) })).status()).toBe(403);

    // Correction: refused, and nothing changed.
    const correction = await request.patch(`${API}/transactions/${target.id}/category`, {
      headers: bearer(viewer.token),
      data: { category: "other_income", apply_always: false },
    });
    expect(correction.status()).toBe(403);
    const after = (await (await request.get(`${API}/analysis/${S.bankJob}/transactions?limit=2000`, { headers: owner })).json()).data.transactions;
    expect(after.find((t: { id: string }) => t.id === target.id).category).toBe("revenue");

    // Briefing release: refused as before.
    const forbidden = await request.post(`${API}/briefing/monday/release`, {
      headers: bearer(viewer.token),
      data: { briefing_id: S.briefingId },
    });
    expect(forbidden.status()).toBe(403);
  });

  test("13. the owner approves the accountant's plan change in the approvals screen", async ({ browser }) => {
    await inNewContext(browser, OWNER, async (page) => {
      await page.goto("/onay");
      await expect(page.getByText("Ödeme planı değişikliği önerileri")).toBeVisible({ timeout: 60_000 });
      await expect(page.getByText(/Yeşil Ambalaj AŞ/).first()).toBeVisible();
      // The screen now lists every kind of decision (role results waiting for the owner too), each in
      // its own section: the plan change's button is the one in the plan change section.
      await page.getByRole("region", { name: "Ödeme planı değişikliği önerileri" }).getByRole("button", { name: "Onayla" }).click();
      await expect(page.getByText("Ödeme planı değişikliği önerileri")).toHaveCount(0, { timeout: 30_000 });
    });
  });

  test("14. the decision records list the accountant's briefing release, with who and when", async ({ request }) => {
    const res = await request.get(`${API}/decision-records?limit=100`, { headers: bearer(S.ownerToken as string) });
    expect(res.status()).toBe(200);
    const { data } = await res.json();
    const releases = data.filter((d: { kind: string; decided_via: string }) => d.kind === "briefing_release" && d.decided_via === "human");
    expect(releases, "the accountant's release is recorded").toHaveLength(1);
    expect(releases[0].decided_by).toBe(S.accountantId);
    expect(releases[0].outcome).toBe("released");
    expect(Date.parse(releases[0].decided_at)).not.toBeNaN();
    // The system's own hold is recorded too, and is not mistaken for a person.
    expect(data.some((d: { kind: string; decided_via: string }) => d.kind === "briefing_release" && d.decided_via === "system")).toBe(true);
  });

  test("14b. the decision records list the owner's category correction, with who and when", async ({ request }) => {
    const res = await request.get(`${API}/decision-records?kind=category_correction`, { headers: bearer(S.ownerToken as string) });
    const { data } = await res.json();
    // One: the owner's correction in step 7. The viewer's attempt in step 12 was refused and left nothing.
    expect(data).toHaveLength(1);
    expect(data[0].decided_by).toBe(S.ownerId);
    expect(data[0].decided_via).toBe("human");
    expect(data[0].outcome).toBe("corrected");
    expect(data[0].before).toEqual({ category: "salary" });
    expect(data[0].after).toEqual({ category: "transfer" });
    expect(Date.parse(data[0].decided_at)).not.toBeNaN();
  });

  test("14c. the decision records list the owner's approval of the plan change, with who and when", async ({ request }) => {
    const res = await request.get(`${API}/decision-records?kind=plan_change&limit=100`, { headers: bearer(S.ownerToken as string) });
    const { data } = await res.json();
    const approvals = data.filter((d: { outcome: string }) => d.outcome === "approved");
    expect(approvals).toHaveLength(1);
    expect(approvals[0].decided_by).toBe(S.ownerId);
    expect(approvals[0].after.self_decided).toBe(false); // the analyst proposed it; the owner decided
    // The analyst's proposal is on record too, as theirs.
    const proposals = data.filter((d: { outcome: string }) => d.outcome === "proposed");
    expect(proposals).toHaveLength(1);
    expect(proposals[0].decided_by).not.toBe(S.ownerId);
    expect(proposals[0].target_id).toBe(approvals[0].target_id);
  });

  // Test 15 (the approve button on the old /ceo screen answering "nothing was done") is gone with the screen:
  // /ceo is a legacy dashboard now and answers "not found" in the pilot build. The unit test
  // action-center-not-connected.test.tsx still pins the component's 501 behaviour.

  test("15b. the accountant (smmm) can try dates on the calendar, but sending is inert and says why: she advises, the company proposes", async ({ browser, request }) => {
    // A payment-date change is the company's commercial decision (docs/payment-plan-approval.md): the
    // API refuses smmm (PROPOSER_ROLES) and the screen no longer offers a button that can only answer 403.
    await inNewContext(browser, ACCOUNTANT, async (page) => {
      await page.goto("/takvim");
      // A payment in the first radar week cannot be brought forward (its "öne al" is disabled), and which
      // payment is in week 1 depends on the day the suite runs (the rent projected on the 2nd is there
      // from the 26th to the 2nd). So: the first date change the screen actually offers, whatever day it is.
      await page.getByRole("button", { name: /1 hafta (ötele|öne al)/, disabled: false }).first().click();
      const send = page.getByRole("button", { name: /: Onaya gönder$/ }).first();
      await expect(send).toHaveAttribute("aria-disabled", "true");
      await expect(send).toHaveAttribute("title", /mali müşavir tavsiye eder/);
      await expect(page.getByText(/Ödeme tarihini değiştirmek şirketin ticari kararıdır/).first()).toBeVisible();
      await send.click({ force: true }); // aria-disabled: Playwright waits for "enabled" otherwise
      await expect(page.getByText(/Öneri onaya gönderildi|Ödeme planı değişti/)).toHaveCount(0);
    });
    const accountant = await login(request, ACCOUNTANT);
    const refused = await request.post(`${API}/ledger/plan-changes`, {
      headers: bearer(accountant.token),
      data: { open_item_id: "x", to_date: "2030-01-01" },
    });
    expect(refused.status()).toBe(403);
  });

  test("16. the invitation link in the e-mail opens a page that says what the invitation is: used, unknown", async ({ browser }) => {
    // The e-mail says {frontend}/auth/accept-invite?token=…; it used to be a 404.
    const used = await openInvitation(browser, S.accountantInviteToken as string);
    try {
      await expect(used.page.getByText("Bu davet zaten kullanılmış")).toBeVisible({ timeout: 60_000 });
      await expect(used.page.getByRole("link", { name: "Giriş yap" })).toBeVisible();
      await expect(used.page.getByRole("button", { name: /katıl/i })).toHaveCount(0);
    } finally {
      await used.close();
    }
    const unknown = await openInvitation(browser, "bu-davet-yok");
    try {
      await expect(unknown.page.getByText("Bu davet bulunamadı")).toBeVisible({ timeout: 60_000 });
    } finally {
      await unknown.close();
    }
  });

  test("17. the workspace screen offers exactly the roles the owner may grant (never owner), each with a line on what it can do", async ({ page }) => {
    await loginInBrowser(page, OWNER);
    await page.goto("/settings/workspace");
    const inviteForm = page.locator("form").filter({ has: page.locator('input[type="email"]') });
    const options = inviteForm.locator("select option");
    await expect(options.first()).toBeAttached({ timeout: 60_000 });
    const values = await options.evaluateAll((all) => all.map((o) => (o as HTMLOptionElement).value));
    expect(values.sort()).toEqual(["admin", "analyst", "cfo", "smmm", "viewer"]); // one owner per company: no "owner"
    await expect(inviteForm.locator("select option[value='smmm']")).toHaveCount(1);
    await expect(page.getByText(/Şirketin mali müşaviri: kayıtları onaylar/)).toBeVisible();
    await expect(page.getByText("Yalnızca görüntüler; hiçbir şeyi değiştirmez.")).toBeVisible();
  });

  test("17b. the owner finds the IP allow-list on the workspace screen, switched off, with the address the server sees for them", async ({ page }) => {
    await loginInBrowser(page, OWNER);
    await page.goto("/settings/workspace");
    await expect(page.getByRole("heading", { name: "IP izin listesi" })).toBeVisible({ timeout: 60_000 });
    await expect(page.getByText(/Durum: kapalı/)).toBeVisible();
    await expect(page.getByText(/Sunucunun sizin için gördüğü adres: \S+/)).toBeVisible();
    await expect(page.getByRole("switch", { name: "IP izin listesini etkinleştir" })).not.toBeChecked();
  });

  test("18. an accountant who already has a company of their own is added to a client through the link, lands in it, and switches between both", async ({ browser, request }) => {
    // Registering through the screen always creates a company, so an accountant normally has one;
    // accepting an invitation used to answer 400 "Zaten başka bir organizasyona üyesiniz".
    const email = `musavir2.${stamp}@example.com`;
    const ownFirm = "Müşavirlik Bürosu";
    await register(request, email, "İkinci Müşavir");
    const own = await login(request, email);
    const created = await request.post(`${API}/org/create`, { headers: bearer(own.token), data: { name: ownFirm } });
    expect(created.status(), await created.text()).toBe(201);
    const token = await inviteOnScreen(browser, email, "smmm");

    // Signed in as somebody else, the invitation says whose it is and does not let them accept.
    await inNewContext(browser, OWNER, async (page) => {
      await page.goto(`/auth/accept-invite?token=${token}`);
      await expect(page.getByText("Bu davet başka bir hesap için")).toBeVisible({ timeout: 60_000 });
      await expect(page.getByRole("button", { name: "Şirkete katıl" })).toHaveCount(0);
    });

    const { page, close } = await openInvitation(browser, token);
    try {
      await expect(page.getByText(/Bu adreste bir hesabınız var/)).toBeVisible({ timeout: 60_000 });
      await page.locator("#password").fill(PASSWORD);
      await page.getByRole("button", { name: "Şirkete katıl" }).click();
      await page.waitForURL(/\/(bu-hafta|nakit-radari|baslangic)/, { timeout: 60_000 });
      noteSignIns(1);
      await acceptNoticePrompt(page, email);

      // They land in the client, with the switcher that two companies give them.
      const switcher = page.getByRole("button", { name: "Şirket değiştir" });
      await expect(switcher).toContainText(COMPANY, { timeout: 60_000 });
      await switcher.click();
      await expect(page.getByRole("menuitemradio", { name: new RegExp(`${COMPANY}.*Mali müşavir`) })).toBeVisible();
      await page.getByRole("menuitemradio", { name: new RegExp(ownFirm) }).click();
      await expect(page.getByRole("button", { name: "Şirket değiştir" })).toContainText(ownFirm, { timeout: 60_000 });
    } finally {
      await close();
    }
  });

  test("with registration invite-only a stranger is refused", async ({ request }) => {
    // The second API runs REGISTRATION_MODE=invite_only on the journey's database. Nobody without an
    // invitation can sign up there, whether or not the address exists, and nothing is created.
    const policy = await request.get(`${API_WITH_MODEL}/auth/registration`);
    expect((await policy.json()).data).toMatchObject({ mode: "invite_only", open: false });
    const stranger = `yabanci-${Date.now()}@example.com`;
    for (const email of [stranger, OWNER]) {
      const res = await request.post(`${API_WITH_MODEL}/auth/register`, { data: { email, password: PASSWORD } });
      expect(res.status(), await res.text()).toBe(403);
      expect((await res.json()).error).toContain("yalnızca davetle");
    }
  });
});
