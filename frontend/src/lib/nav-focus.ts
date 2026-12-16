import { isHrefAvailable } from "@/lib/legacy-dashboards";
import { EXPERIMENTAL_GROUP } from "@/lib/nav-items";
import { hasRoleClass, isReadOnlyViewer, type RoleClass } from "@/lib/roles";

/**
 * Which menu entries a company in focus mode sees (plan v10 §O0).
 *
 * A pilot company pilots one flow: connect its documents, read its ledger and
 * cash, act on it. Everything else stays in the product and is only hidden from
 * the menu; its URLs still open.
 */
export const FOCUS_HREFS: ReadonlySet<string> = new Set([
  "/bu-hafta",
  "/baslangic",
  "/nakit-radari",
  "/cek-senet",
  "/baglan",
  "/upload",
  "/bekleyen-kayitlar",
  "/settings/workspace",
  // The weekly loop closes with approval and the report (DESIGN.md: Observe, Orient, Decide, Act).
  "/onay",
  "/takvim",
  "/reports",
  // Who decided what: read by owner, admin, cfo, smmm and analyst (the entry itself is role-gated, see NavItem.cls).
  "/kararlar",
  // One page per customer, reached from the receivables of the week.
  "/musteriler",
]);

/**
 * What a read-only member (an invited accountant, role `viewer`) is offered: the screens that read and show nothing
 * they cannot use. Every other entry leads to a writer's page or to a refusal, so it is not drawn.
 */
export const VIEWER_HREFS: ReadonlySet<string> = new Set(["/bu-hafta", "/nakit-radari"]);

/**
 * Pages a read-only member can still open by typing the address, whose every request the server refuses: they used to
 * draw a failure text, an empty state ("no report yet", "upload a document") or a form, each of which says something
 * untrue about the company. The shell shows the permission sentence and the way back to the week instead.
 */
export const VIEWER_REFUSED_PAGES: readonly string[] = ["/bekleyen-kayitlar", "/billing", "/reports", "/pnl"];

/** Whether a read-only member is refused this path (the page itself or one below it). */
export function isViewerRefusedPage(role: string | null | undefined, pathname: string): boolean {
  return isReadOnlyViewer(role) && VIEWER_REFUSED_PAGES.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

export type SizeProfile = "micro" | "small" | "medium";

/**
 * The finance screens a "small" profile adds in focus mode. None any more: forecast, budget and tax are experimental
 * screens now and sit in the experimental group, which focus mode does not filter.
 */
export const FINANCE_HREFS: readonly string[] = [];

/**
 * What a confirmed company-size profile does to the menu, in one place.
 *
 * - `focusDefault`: whether confirming the profile switches focus mode on (unless a person has ever
 *   chosen focus mode themselves; the server decides that, `size_profile` mirrors `FOCUS_DEFAULT` there).
 * - `focusHrefs`: the entries visible while focus mode is on. micro: the pilot flow; small: the flow plus
 *   the finance screens; medium: the pilot flow when someone chose focus mode, otherwise the menu is full.
 *
 * Only the menu changes. Every route stays reachable by URL and nothing is permission-gated by profile.
 * The experimental group is not part of the flow and not filtered here: it is one collapsed group at the bottom.
 */
export const PROFILE_NAV: Record<SizeProfile, { focusDefault: boolean; focusHrefs: ReadonlySet<string> }> = {
  micro: { focusDefault: true, focusHrefs: FOCUS_HREFS },
  small: { focusDefault: true, focusHrefs: new Set([...FOCUS_HREFS, ...FINANCE_HREFS]) },
  medium: { focusDefault: false, focusHrefs: FOCUS_HREFS },
};

export type NavOptions = {
  hasTrPack: boolean;
  focusMode: boolean;
  sizeProfile?: SizeProfile | null;
  /** The signed-in role. An entry that names a role class is drawn only once the role is known and is in it. */
  role?: string | null;
  /** The signed-in person runs the platform. An entry marked `operator` is drawn only when this is true. */
  isOperator?: boolean | null;
};

type NavItem = { href: string; trPack?: boolean; cls?: RoleClass; operator?: boolean };
type NavGroup<T extends NavItem> = { label: string; items: T[] };

/** An entry for one role class is not offered to anyone else, and not under "Daha fazla" either. */
function roleHides(item: NavItem, { role, isOperator }: NavOptions): boolean {
  if (item.operator && !isOperator) return true;
  if (isReadOnlyViewer(role) && !VIEWER_HREFS.has(item.href)) return true;
  return item.cls !== undefined && !hasRoleClass(role, item.cls);
}

function shown(item: NavItem, options: NavOptions): boolean {
  const { hasTrPack, focusMode, sizeProfile } = options;
  if (item.trPack && !hasTrPack) return false;
  if (roleHides(item, options)) return false;
  if (!isHrefAvailable(item.href)) return false;
  if (!focusMode) return true;
  return (sizeProfile ? PROFILE_NAV[sizeProfile].focusHrefs : FOCUS_HREFS).has(item.href);
}

/** An experimental entry is not in the pilot flow, so focus mode does not hide it; role, Turkey pack and legacy switches still do. */
function shownExperimental(item: NavItem, options: NavOptions): boolean {
  if (item.trPack && !options.hasTrPack) return false;
  return !roleHides(item, options) && isHrefAvailable(item.href);
}

/** The groups a company sees: the Turkey pack entries need the pack, and focus mode keeps only the flow its profile allows. */
export function visibleNavGroups<T extends NavItem, G extends NavGroup<T>>(
  groups: readonly G[],
  options: NavOptions,
): G[] {
  return groups
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => (group.label === EXPERIMENTAL_GROUP ? shownExperimental(item, options) : shown(item, options))),
    }))
    .filter((group) => group.items.length > 0);
}

/** What focus mode hides from the menu, each entry once: it is listed under "Daha fazla" and still opens. */
export function hiddenNavItems<G extends NavGroup<NavItem>>(groups: readonly G[], options: NavOptions): G["items"][number][] {
  const seen = new Set<string>();
  // The experimental group is never "hidden": it is always drawn, collapsed, at the bottom.
  return groups.filter((group) => group.label !== EXPERIMENTAL_GROUP).flatMap((group) => group.items).filter((item) => {
    // A legacy dashboard that is switched off is not "hidden": it does not exist, so it is not offered under "Daha fazla" either.
    if ((item.trPack && !options.hasTrPack) || roleHides(item, options) || !isHrefAvailable(item.href) || shown(item, options) || seen.has(item.href)) return false;
    seen.add(item.href);
    return true;
  });
}
