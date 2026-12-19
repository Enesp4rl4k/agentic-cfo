/**
 * The menu (plan v11 A0.6, G16). Group and item labels are i18n keys, never copy:
 * the sidebar and the breadcrumb read `t.menu.groups[label]` and `t.menu.items[labelKey]`.
 * `label` on a group is its stable id; focus mode (lib/nav-focus) filters by href.
 */
import {
  Activity, ArrowRightLeft, Banknote, BarChart2, Building2, CalendarDays, ClipboardList, Cpu, CreditCard, Crown, DollarSign, Download, FileCheck, FileSearch, FileText, Filter, Layers, LayoutDashboard, Link2, Megaphone, MessageSquare, Newspaper, PieChart, Receipt, Rocket, Shield, ShieldAlert, ShieldCheck, TrendingUp, Users, Waves, Zap,
} from "lucide-react";
import type { MessageTree } from "@/lib/i18n";
import type { RoleClass } from "@/lib/roles";

export type MenuGroupKey = keyof MessageTree["menu"]["groups"];
export type MenuItemKey = keyof MessageTree["menu"]["items"];

/** The group that holds every screen the positioning does not cover (collapsed, last). */
export const EXPERIMENTAL_GROUP: MenuGroupKey = "deneysel";

type NavEntry = { href: string; labelKey: MenuItemKey; icon: typeof Rocket; trPack?: boolean; cls?: RoleClass; operator?: boolean };

export const NAV_GROUPS: { label: MenuGroupKey; items: NavEntry[] }[] = [
  {
    // The weekly loop in the order it is lived: documents, route, decision, report (#64).
    label: "hafta",
    items: [
      { href: "/bu-hafta", labelKey: "buHafta", icon: ClipboardList },
      { href: "/baglan", labelKey: "baglan", icon: Link2 },
      { href: "/bekleyen-kayitlar", labelKey: "bekleyenKayitlar", icon: FileSearch },
      { href: "/nakit-radari", labelKey: "nakitRadari", icon: Waves },
      // Customer cards: reminder drafts and the owner's statements live there, so the writer roles (decision_history-style gate).
      { href: "/musteriler", labelKey: "customers", icon: Users, cls: "writer" },
      { href: "/cek-senet", labelKey: "cekSenet", icon: Banknote, cls: "contributor" },
      { href: "/takvim", labelKey: "takvim", icon: CalendarDays },
      { href: "/onay", labelKey: "onay", icon: FileCheck },
      // The decision history is read by owner, admin, cfo, smmm and analyst (decision_history.py: require_contributor).
      { href: "/kararlar", labelKey: "kararlar", icon: ShieldCheck, cls: "contributor" },
      { href: "/reports", labelKey: "reports", icon: FileText },
    ],
  },
  {
    label: "ayarlar",
    items: [
      { href: "/baslangic", labelKey: "baslangic", icon: Rocket },
      { href: "/settings/workspace", labelKey: "workspace", icon: Building2 },
      { href: "/settings/alerts", labelKey: "alerts", icon: Zap },
      { href: "/settings/privacy", labelKey: "privacy", icon: ShieldCheck },
      { href: "/smmm-onay", labelKey: "smmmOnay", icon: FileCheck, trPack: true },
      { href: "/billing", labelKey: "billing", icon: CreditCard },
      { href: "/pilot", labelKey: "pilot", icon: Users, operator: true },
    ],
  },
  {
    // Everything the weekly promise does not cover: forecasts, simulators, role dashboards, the chat. The routes
    // keep working; each page says so in one line (ExperimentalNotice). Never in the main menu.
    label: EXPERIMENTAL_GROUP,
    items: [
      { href: "/command-center", labelKey: "commandCenter", icon: Activity },
      { href: "/bulten", labelKey: "bulten", icon: Newspaper },
      { href: "/kurumsallasma", labelKey: "kurumsallasma", icon: TrendingUp },
      { href: "/iliskili-taraf", labelKey: "iliskiliTaraf", icon: Users },
      { href: "/pnl", labelKey: "pnl", icon: DollarSign },
      { href: "/cashflow", labelKey: "cashflow", icon: Waves },
      { href: "/forecast", labelKey: "forecast", icon: TrendingUp },
      { href: "/budget", labelKey: "budget", icon: PieChart },
      { href: "/tax", labelKey: "tax", icon: Receipt },
      { href: "/trends", labelKey: "trends", icon: BarChart2 },
      { href: "/anomalies", labelKey: "anomalies", icon: ShieldAlert },
      { href: "/transactions", labelKey: "transactions", icon: ArrowRightLeft },
      { href: "/analytics/monte-carlo", labelKey: "monteCarlo", icon: TrendingUp },
      { href: "/analytics/working-capital", labelKey: "workingCapital", icon: DollarSign },
      { href: "/analytics/break-even", labelKey: "breakEven", icon: BarChart2 },
      { href: "/analytics/cohort", labelKey: "cohort", icon: Users },
      { href: "/cfo", labelKey: "cfo", icon: DollarSign },
      { href: "/cto", labelKey: "cto", icon: Cpu },
      { href: "/ceo", labelKey: "ceo", icon: Crown },
      { href: "/cmo", labelKey: "cmo", icon: Megaphone },
      { href: "/coo", labelKey: "coo", icon: Layers },
      { href: "/chro", labelKey: "chro", icon: Users },
      { href: "/risk", labelKey: "risk", icon: Shield },
      { href: "/risk/cascade", labelKey: "cascade", icon: Zap },
      { href: "/compliance", labelKey: "compliance", icon: ShieldCheck },
      { href: "/audit", labelKey: "audit", icon: FileSearch },
      { href: "/sensitivity", labelKey: "sensitivity", icon: Activity },
      { href: "/tetikler", labelKey: "tetikler", icon: Filter },
      { href: "/chat", labelKey: "chat", icon: MessageSquare },
      { href: "/intelligence", labelKey: "intelligence", icon: Activity },
      { href: "/simulation", labelKey: "simulation", icon: Zap },
      { href: "/integrations", labelKey: "integrations", icon: Link2 },
      { href: "/templates", labelKey: "templates", icon: Download },
      { href: "/tr-vertical", labelKey: "trVertical", icon: Zap, trPack: true },
      { href: "/smmm", labelKey: "smmm", icon: Users, trPack: true },
    ],
  },
];

/** The entries of the experimental group, by path. */
export const EXPERIMENTAL_HREFS: readonly string[] = [
  ...NAV_GROUPS.filter((g) => g.label === EXPERIMENTAL_GROUP).flatMap((g) => g.items.map((i) => i.href)),
  // Reachable only by typing the address (no menu entry): the first shows fixed macro figures, the second a benchmark that
  // does not exist for the pilot. Closed in focus mode like the rest (pilot rehearsal 6, finding 3).
  "/analytics",
  "/comparison",
  // Screens that speak of sending (Slack, alert e-mail) or of a queue of their own ("kuyruk boş" beside decisions waiting
  // elsewhere): closed in the pilot like the rest (pilot rehearsal 7, finding 5).
  "/settings/alerts",
  "/smmm-onay",
];

/** Whether an in-app path (query and hash ignored) is an experimental screen or one below it. */
export function isExperimentalHref(path: string): boolean {
  const clean = path.split(/[?#]/)[0].replace(/\/+$/, "") || "/";
  return EXPERIMENTAL_HREFS.some((href) => clean === href || clean.startsWith(`${href}/`));
}
