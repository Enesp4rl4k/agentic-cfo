/**
 * The menu follows the positioning (docs urun-yonetimi/tiphys/KONUMLANDIRMA.md): the main groups hold only screens
 * on an explicit allowlist, and every other screen reachable from the menu sits in ONE collapsed group at the
 * bottom, "Deneysel", whose pages say in one line that they rest on assumptions.
 */
import { describe, it, expect } from "vitest";
import { EXPERIMENTAL_GROUP, EXPERIMENTAL_HREFS, NAV_GROUPS, isExperimentalHref } from "@/lib/nav-items";
import { hiddenNavItems, visibleNavGroups } from "@/lib/nav-focus";
import { getMessages } from "@/lib/i18n";

/** The only screens the main menu may offer. Adding one is a positioning decision, made here on purpose. */
const MAIN_MENU_ALLOWLIST = [
  "/bu-hafta", "/baglan", "/bekleyen-kayitlar", "/nakit-radari", "/musteriler", "/cek-senet", "/takvim", "/onay",
  "/kararlar", "/reports", "/baslangic", "/settings/workspace", "/settings/alerts", "/settings/privacy", "/smmm-onay", "/billing", "/pilot",
];

const itemsOf = (label: string) => NAV_GROUPS.filter((g) => g.label === label).flatMap((g) => g.items.map((i) => i.href));
const mainHrefs = NAV_GROUPS.filter((g) => g.label !== EXPERIMENTAL_GROUP).flatMap((g) => g.items.map((i) => i.href));

describe("the main menu is an allowlist", () => {
  it("offers nothing outside the allowlist", () => {
    expect(mainHrefs.filter((href) => !MAIN_MENU_ALLOWLIST.includes(href))).toEqual([]);
  });

  it("offers every screen the positioning covers", () => {
    for (const href of ["/bu-hafta", "/nakit-radari", "/musteriler", "/cek-senet", "/takvim", "/kararlar", "/baglan", "/bekleyen-kayitlar", "/reports", "/settings/workspace", "/billing"]) {
      expect(mainHrefs, href).toContain(href);
    }
  });

  it("puts the off-position screens in the one experimental group, and the group last", () => {
    for (const href of [
      "/analytics/monte-carlo", "/sensitivity", "/simulation", "/risk", "/risk/cascade", "/chat", "/cto", "/cmo", "/chro", "/coo", "/ceo",
      "/command-center", "/tr-vertical", "/intelligence", "/smmm", "/forecast", "/cashflow", "/pnl", "/bulten",
    ]) {
      expect(itemsOf(EXPERIMENTAL_GROUP), href).toContain(href);
    }
    expect(NAV_GROUPS[NAV_GROUPS.length - 1].label).toBe(EXPERIMENTAL_GROUP);
    expect(NAV_GROUPS.filter((g) => g.label === EXPERIMENTAL_GROUP)).toHaveLength(1);
  });

  it("lists no screen twice", () => {
    const all = NAV_GROUPS.flatMap((g) => g.items.map((i) => i.href));
    expect(new Set(all).size).toBe(all.length);
  });
});

describe("what each role is offered", () => {
  const roles = ["owner", "admin", "cfo", "smmm", "viewer"] as const;
  for (const role of roles) {
    it(`${role}: every entry outside the allowlist is in the experimental group`, () => {
      const groups = visibleNavGroups(NAV_GROUPS, { hasTrPack: true, focusMode: false, role, isOperator: true });
      const outside = groups.filter((g) => g.label !== EXPERIMENTAL_GROUP).flatMap((g) => g.items.map((i) => i.href));
      expect(outside.filter((href) => !MAIN_MENU_ALLOWLIST.includes(href))).toEqual([]);
      const labels = groups.map((g) => g.label);
      if (labels.includes(EXPERIMENTAL_GROUP)) expect(labels[labels.length - 1]).toBe(EXPERIMENTAL_GROUP);
    });
  }

  it("a read-only viewer is offered no experimental screen at all", () => {
    const groups = visibleNavGroups(NAV_GROUPS, { hasTrPack: true, focusMode: false, role: "viewer" });
    expect(groups.some((g) => g.label === EXPERIMENTAL_GROUP)).toBe(false);
  });

  it("focus mode draws no experimental screen, and the group with it; without focus mode the group is last", () => {
    const focused = visibleNavGroups(NAV_GROUPS, { hasTrPack: true, focusMode: true, role: "owner", sizeProfile: "micro" });
    expect(focused.some((g) => g.label === EXPERIMENTAL_GROUP)).toBe(false);
    expect(focused.flatMap((g) => g.items.map((i) => i.href)).filter((h) => isExperimentalHref(h))).toEqual([]);
    const full = visibleNavGroups(NAV_GROUPS, { hasTrPack: true, focusMode: false, role: "owner" });
    expect(full[full.length - 1].label).toBe(EXPERIMENTAL_GROUP);
  });

  it("focus mode does not list an experimental screen under 'more' either", () => {
    const more = hiddenNavItems(NAV_GROUPS, { hasTrPack: true, focusMode: true, role: "owner", sizeProfile: "micro" }).map((i) => i.href);
    expect(more.filter((h) => itemsOf(EXPERIMENTAL_GROUP).includes(h))).toEqual([]);
  });
});

describe("experimental routes", () => {
  it("recognises the screen and anything below it, never a neighbour with the same prefix", () => {
    expect(isExperimentalHref("/analytics/monte-carlo")).toBe(true);
    expect(isExperimentalHref("/risk/cascade/")).toBe(true);
    expect(isExperimentalHref("/chat?job=1")).toBe(true);
    expect(isExperimentalHref("/smmm-onay")).toBe(true);        // closed in the pilot (rehearsal 7, finding 5)
    expect(isExperimentalHref("/settings/alerts")).toBe(true);
    expect(isExperimentalHref("/settings/workspace")).toBe(false);
    expect(isExperimentalHref("/bu-hafta")).toBe(false);
    expect(EXPERIMENTAL_HREFS.length).toBeGreaterThan(20);
  });

  it("speaks the one-line notice in both languages", () => {
    expect(getMessages("tr").menu.experimentalNotice).toBe("Deneysel ekran: buradaki sonuçlar varsayıma dayanır ve haftalık özetin parçası değildir.");
    expect(getMessages("en").menu.experimentalNotice).toMatch(/^Experimental screen/);
    expect(getMessages("tr").menu.groups.deneysel).toBe("Deneysel");
  });
});
