/**
 * Small findings of the second observation run, each with the words the owner now reads:
 * a refused pilot sign-up names the field, a decision row never draws a dash for a side that was not recorded,
 * a long runway working is folded, a read-only member is not sent to a screen that is closed to them, and the
 * words that mixed "siz" with "sen", showed English or showed a developer's parameter name are gone.
 */
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useSession } from "next-auth/react";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams("token=tok-1"),
  usePathname: () => "/auth/pilot-invite",
}));
vi.mock("next/link", async () => (await import("./dashboard-mocks")).nextLinkModule);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/hooks/useCan", () => ({ useCan: () => ({ allowed: true, reason: null, note: null }) }));

import PilotInvitePage from "@/app/auth/pilot-invite/page";
import { DecisionHistoryRows } from "@/components/decisions/DecisionHistoryRows";
import { RunwayCard } from "@/components/radar/RunwayCard";
import { BaseCurrencyNotice } from "@/components/ui/other-currency-lines";
import { getMessages } from "@/lib/i18n";

const tr = getMessages("tr");

describe("pilot invitation sign-up", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (String(url).endsWith("/pilot/invite/preview")) {
        return { ok: true, status: 200, json: async () => ({ data: { state: "valid", email: "ayse@firma.test", company_name: "Deniz Tekstil A.Ş.", registration_closed: false } }) };
      }
      return {
        ok: false, status: 422,
        json: async () => ({ data: null, error: "Geçersiz istek parametreleri", status_code: 422, details: [{ type: "value_error", loc: ["body", "email"], msg: "x" }] }),
      };
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it("names the refused field and what to do, never the request envelope's 'Geçersiz istek parametreleri'", async () => {
    render(<PilotInvitePage />);
    fireEvent.change(await screen.findByLabelText(tr.pilotInvite.password), { target: { value: "uzun-bir-sifre-1" } });
    fireEvent.click(screen.getByRole("button", { name: tr.pilotInvite.submit }));
    const alert = await screen.findByRole("alert");
    await waitFor(() => expect(alert.textContent).toContain("E-posta adresi geçerli görünmüyor."));
    expect(alert.textContent).toContain("Bu adres davetle geldi; doğru adresle yeni bir davet isteyin.");
    expect(alert.textContent).not.toContain("Geçersiz istek parametreleri");
  });
});

describe("a decision row", () => {
  const row = (before: string[], after: string[]) => ({
    id: "d1", kind: "owner_statement", outcome: "done", decided_at: "2026-12-16T08:00:00Z", decided_via: "human", decided_by: "u1",
    rule_id: null, target_type: "briefing", target_id: "b1", subject: { type: "briefing", label: null },
    before: null, after: null, before_lines: before, after_lines: after, shown_text: null, shown_week_start: null,
    state: "undetermined", facts: [], supersedes_id: null, superseded_by_id: null,
  });
  const line = (before: string[], after: string[]) => {
    const { container } = render(<DecisionHistoryRows rows={[row(before, after)] as never} names={{}} onOpen={() => {}} />);
    return container.querySelector('[data-testid="history-change"]')?.textContent ?? "";
  };

  it("draws 'before → after' only when both were recorded, and a recorded side alone as itself", () => {
    expect(line([], ["Eylem türü: Erken tahsilat"])).toBe("Kaydedilen: Eylem türü: Erken tahsilat");
    cleanup();
    expect(line(["Eylem türü: Erken tahsilat"], [])).toBe("Önceki hâli: Eylem türü: Erken tahsilat");
    cleanup();
    expect(line(["Tutar: 1"], ["Tutar: 2"])).toBe("Tutar: 1 → Tutar: 2");
  });
});

describe("the runway card", () => {
  const props = { status: "computed", level: null, basis: "assumed", months: 2.2, copy: tr.cashRadar, locale: "tr-TR" };
  const long = "15 Aralık 2026 ekstresindeki bakiyeye göre kasa ₺528.578,00; Eylül -₺241.869,00, Ekim -₺322.044,00, Kasım -₺154.242,00 → ortalama aylık net nakit çıkışı ₺239.385,00. Bu hızla nakit yaklaşık 2,2 ay yeter. Not: 30 Eylül 2026 tarihli çıkış, bu aylardaki net çıkışın yarısından fazlası.";

  it("keeps the figure in view and folds a long working behind a summary", () => {
    render(<RunwayCard {...props} text={long} foldLong />);
    expect(screen.getByTestId("runway-value").textContent).toBe("2,2 ay");
    const details = screen.getByText(tr.cashRadar.runwayHow).closest("details") as HTMLElement;
    expect(details).not.toHaveAttribute("open");
    expect(details.textContent).toContain("ortalama aylık net nakit çıkışı");
  });

  it("leaves a short sentence, and an unknown runway's reason, in plain view", () => {
    const first = render(<RunwayCard {...props} text="Bu hızla nakit yaklaşık 2,2 ay yeter." />);
    expect(screen.queryByText(tr.cashRadar.runwayHow)).toBeNull();
    first.unmount();
    render(<RunwayCard {...props} months={null} status="unknown" text={long} foldLong />);
    expect(screen.queryByText(tr.cashRadar.runwayHow)).toBeNull();
    expect(screen.getByTestId("runway-text").closest("details")).toBeNull();
  });

  it("is never folded where it is not asked to be (the radar and the forecast state the working in full)", () => {
    render(<RunwayCard {...props} text={long} />);
    expect(screen.queryByText(tr.cashRadar.runwayHow)).toBeNull();
    expect(screen.getByTestId("runway-text").closest("details")).toBeNull();
  });
});

describe("the currency prompt", () => {
  it("links the owner to the confirming screen", () => {
    vi.mocked(useSession).mockReturnValue({ data: { user: { id: "1", role: "owner", orgId: "o" } }, status: "authenticated" } as never);
    render(<BaseCurrencyNotice state="single_unconfirmed" base="TRY" />);
    expect(screen.getByRole("link", { name: "Para birimini onayla" })).toHaveAttribute("href", "/bekleyen-kayitlar#para-birimi");
  });

  it("does not send a read-only member to a screen closed to them: it says who confirms", () => {
    vi.mocked(useSession).mockReturnValue({ data: { user: { id: "1", role: "viewer", orgId: "o" } }, status: "authenticated" } as never);
    render(<BaseCurrencyNotice state="single_unconfirmed" base="TRY" />);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText("Şirket para birimini şirketin sahibi ya da yöneticisi onaylar.")).toBeInTheDocument();
  });
});

describe("words", () => {
  const flat = (node: unknown, out: string[] = []): string[] => {
    if (typeof node === "string") out.push(node);
    else if (node && typeof node === "object") Object.values(node).forEach((v) => flat(v, out));
    return out;
  };
  const all = flat(tr);

  it("addresses the owner as 'siz' on every screen the run found mixing in 'sen'", () => {
    expect(tr.onay.subtitle).toBe("Sistem emin olmadığı kalemi tahmin etmez; seçimi size bırakır. Siz onaylamadan o kalem rotaya girmez.");
    expect(tr.bulten.savedDoneUnverified).toContain("Yaptığınızı bildirdiniz");
    expect(tr.cashRadar.answerClear).toBe("Girilen kalemlere göre kasa 13 hafta içinde eksiye düşmüyor.");
  });

  it("names the first breadcrumb step in Turkish, and shows no English or parameter name in the screens of the run", () => {
    expect(tr.menu.items.dashboard).toBe("Ana ekran");
    expect(tr.menu.items.trVertical).toBe("Türkiye otopilotu");
    expect(all.join("\n")).not.toMatch(/budget_input|SOX\)|2D Matrix|TR Otopilot|Savunulabilirlik paketi mührü|Uyum bildirimi \(ihlal, SOX\)/);
    expect(tr.decisionLog.kinds.compliance_filing).toBe("Uyum bildirimi (ihlal)");
  });

  it("says one thing about a plan that cannot be bought: nothing about an administrator above an owner", () => {
    expect(tr.billing.noCheckout).toBe("Şu an çevrimiçi ödeme açık değil; plan bu ekrandan değiştirilemez. Bu sayfada yalnızca mevcut planınız ve yükleme hakkınız görünür.");
    expect(all.join("\n")).not.toContain("platform yöneticinizle");
  });

  it("tells the owner who invites an accountant that the month-end package is not theirs", () => {
    expect(tr.accountantAccess.cannotMonthEnd).toContain("Ay sonu paketini kullanamaz");
  });

  it("counts four required steps and says the fifth does not count", () => {
    expect(tr.baslangic.progress.count).toBe("Gerekli {total} adımdan {done}'i tamam; beşinci adım isteğe bağlı, sayıya girmez");
  });
});

describe("no link that goes nowhere", () => {
  it("the report downloads are buttons that fetch with the session, not '#' links", async () => {
    const fs = await import("node:fs");
    const path = await import("node:path");
    for (const file of ["app/(dashboard)/reports/page.tsx", "app/(dashboard)/cfo/page.tsx", "app/auth/register/page.tsx"]) {
      expect(fs.readFileSync(path.resolve(__dirname, "..", file), "utf8"), file).not.toMatch(/href="#"/);
    }
  });

  it("the sign-up page says the terms are not published instead of linking to nothing", async () => {
    const { default: RegisterPage } = await import("@/app/auth/register/page");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ data: { open: true } }) }));
    render(<RegisterPage />);
    await screen.findByRole("heading", { name: "Hesap Oluştur" });
    expect(screen.getByText("Kullanım koşulları ve aydınlatma metni henüz yayımlanmadı; yayımlandığında onayınız istenecek.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Kullanım Şartları|Gizlilik Politikası/ })).toBeNull();
    vi.unstubAllGlobals();
  });
});
