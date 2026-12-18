/**
 * Plan v10 §O0 — focus mode keeps the pilot flow in the menu and nothing else.
 * The menu entries are listed here by hand, from what the pilot flow needs.
 */
import { afterEach, describe, it, expect, vi } from "vitest";
import { FINANCE_HREFS, FOCUS_HREFS, PROFILE_NAV, hiddenNavItems, isLinkOffered, visibleNavGroups, type SizeProfile } from "@/lib/nav-focus";
import { NAV_GROUPS } from "@/lib/nav-items";
import { isHrefAvailable } from "@/lib/legacy-dashboards";

const GROUPS = [
  {
    label: "General",
    items: [
      { href: "/baslangic" },
      { href: "/command-center" },
      { href: "/kurumsallasma" },
      { href: "/baglan" },
      { href: "/pnl" },
    ],
  },
  { label: "Finance", items: [{ href: "/cashflow" }, { href: "/budget" }, { href: "/tax" }] },
  { label: "C-Suite", items: [{ href: "/cto" }, { href: "/cmo" }, { href: "/coo" }, { href: "/chro" }, { href: "/ceo" }] },
  { label: "Portal", items: [{ href: "/smmm", trPack: true }, { href: "/settings/workspace" }] },
];

const hrefs = (groups: { items: { href: string }[] }[]) => groups.flatMap((g) => g.items.map((i) => i.href));

afterEach(() => vi.unstubAllEnvs());

describe("visibleNavGroups", () => {
  it("shows every entry when focus mode is off (legacy dashboards switched on)", () => {
    vi.stubEnv("NEXT_PUBLIC_LEGACY_DASHBOARDS", "true");
    const shown = visibleNavGroups(GROUPS, { hasTrPack: true, focusMode: false });
    expect(hrefs(shown)).toEqual(hrefs(GROUPS));
  });

  it("keeps the pilot flow and hides the rest in focus mode", () => {
    const shown = hrefs(visibleNavGroups(GROUPS, { hasTrPack: true, focusMode: true }));
    expect(shown).toEqual(["/baslangic", "/baglan", "/settings/workspace"]);
  });

  it("leaves out the groups focus mode empties", () => {
    const labels = visibleNavGroups(GROUPS, { hasTrPack: true, focusMode: true }).map((g) => g.label);
    expect(labels).toEqual(["General", "Portal"]);
  });

  it("still asks the Turkey pack for its own entries", () => {
    expect(hrefs(visibleNavGroups(GROUPS, { hasTrPack: false, focusMode: false }))).not.toContain("/smmm");
  });

  it("keeps the held records in the focus list, and the experimental screens out of it", () => {
    expect(FOCUS_HREFS.has("/bekleyen-kayitlar")).toBe(true);
    for (const href of ["/bulten", "/command-center", "/pnl", "/cashflow"]) expect(FOCUS_HREFS.has(href)).toBe(false);
  });

  it("names no role screen in the focus list", () => {
    for (const href of ["/cto", "/cmo", "/coo", "/chro", "/ceo"]) expect(FOCUS_HREFS.has(href)).toBe(false);
  });
});

const PROFILES: SizeProfile[] = ["micro", "small", "medium"];
// The owner sees every entry: some (the decision log) are drawn only for the roles that may read them.
const FULL = { hasTrPack: true, focusMode: false, role: "owner" } as const;
const EXPERIMENTAL = new Set(NAV_GROUPS.filter((g) => g.label === "deneysel").flatMap((g) => g.items.map((i) => i.href)));
// Focus mode filters the main groups and draws no experimental entry; `EXPERIMENTAL` is what the full menu adds.
const withExperimental = (hrefs: Iterable<string>) => new Set([...hrefs].filter((href) => isHrefAvailable(href)));
const menu = (opts: { focusMode: boolean; sizeProfile?: SizeProfile | null }) =>
  new Set(hrefs(visibleNavGroups(NAV_GROUPS, { hasTrPack: true, role: "owner", ...opts })));

describe("PROFILE_NAV: the menu by company-size profile", () => {
  it("states each profile once, with the focus default the server mirrors", () => {
    expect(PROFILES.map((p) => [p, PROFILE_NAV[p].focusDefault])).toEqual([["micro", true], ["small", true], ["medium", false]]);
  });

  it("every entry it names is a real menu entry", () => {
    const real = new Set(NAV_GROUPS.flatMap((g) => g.items.map((i) => i.href)));
    for (const p of PROFILES) for (const href of PROFILE_NAV[p].focusHrefs) expect(real.has(href)).toBe(true);
    for (const href of FINANCE_HREFS) expect(real.has(href)).toBe(true);
  });

  it("micro keeps the pilot flow, small adds no finance screen (they are experimental now), medium keeps the pilot flow only when focus is chosen", () => {
    expect(menu({ focusMode: true, sizeProfile: "micro" })).toEqual(withExperimental(FOCUS_HREFS));
    expect(menu({ focusMode: true, sizeProfile: "small" })).toEqual(withExperimental([...FOCUS_HREFS, ...FINANCE_HREFS]));
    expect(menu({ focusMode: true, sizeProfile: "medium" })).toEqual(withExperimental(FOCUS_HREFS));
  });

  it("without focus mode every profile shows the full menu, and no profile shows less than none", () => {
    const all = menu({ focusMode: false });
    for (const p of PROFILES) expect(menu({ focusMode: false, sizeProfile: p })).toEqual(all);
    expect(menu({ focusMode: true })).toEqual(withExperimental(FOCUS_HREFS));
  });

  it("lists what focus mode hides, each once, so every screen stays one click away", () => {
    const hidden = hiddenNavItems(NAV_GROUPS, { ...FULL, focusMode: true, sizeProfile: "micro" }).map((i) => i.href);
    expect(new Set(hidden).size).toBe(hidden.length);
    expect(hidden).toContain("/billing");
    expect(hidden).toContain("/settings/privacy");
    // The experimental group is neither drawn nor listed under "Daha fazla" in focus mode.
    expect(hidden).not.toContain("/forecast");
    expect(hiddenNavItems(NAV_GROUPS, FULL)).toEqual([]);
    const shownAndHidden = new Set([...menu({ focusMode: true, sizeProfile: "micro" }), ...hidden]);
    expect(shownAndHidden).toEqual(new Set([...menu({ focusMode: false })].filter((href) => !EXPERIMENTAL.has(href))));
  });
});

describe("a read-only member (the invited accountant) is offered only what reads", () => {
  const options = { hasTrPack: true, focusMode: false, role: "viewer" };

  it("sees the week and the cash radar, and nothing that leads to a writer's page or a refusal", () => {
    expect(hrefs(visibleNavGroups(NAV_GROUPS, options)).sort()).toEqual(["/bu-hafta", "/nakit-radari"]);
  });

  it("is offered nothing under 'more' either, in focus mode too", () => {
    expect(hiddenNavItems(NAV_GROUPS, { ...options, focusMode: true })).toEqual([]);
    expect(hrefs(visibleNavGroups(NAV_GROUPS, { ...options, focusMode: true })).sort()).toEqual(["/bu-hafta", "/nakit-radari"]);
  });

  it("does not change what the owner or an analyst sees", () => {
    for (const role of ["owner", "admin", "cfo", "smmm", "analyst"]) {
      expect(hrefs(visibleNavGroups(NAV_GROUPS, { ...options, role })).length).toBeGreaterThan(3);
    }
  });
});

describe("isLinkOffered: a pilot screen does not link into the experimental group in focus mode", () => {
  it("drops an experimental target (with query) in focus mode and keeps it without", () => {
    for (const href of ["/pnl", "/bulten", "/cfo", "/simulation", "/command-center"]) {
      expect(isLinkOffered(href, true), href).toBe(false);
      expect(isLinkOffered(href, false), href).toBe(true);
    }
  });

  it("keeps the pilot screens in focus mode", () => {
    for (const href of ["/nakit-radari", "/onay", "/bekleyen-kayitlar", "/reports", "/baglan"]) expect(isLinkOffered(href, true), href).toBe(true);
  });
});
