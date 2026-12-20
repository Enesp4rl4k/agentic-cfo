"use client";

import { useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { usePathname, useSearchParams } from "next/navigation";
import { useSession, signOut } from "next-auth/react";
import { Logo } from "@/components/ui/logo";
import { brand } from "@/lib/branding";
import { DemoBanner } from "@/components/ui/demo-banner";
import { OnboardingBanner } from "@/components/ui/onboarding-banner";
import { SystemStatusWidget } from "@/components/ui/system-status";
import { NotificationBell } from "@/components/ui/notification-bell";
import { OrgSwitcher } from "@/components/ui/org-switcher";
import { ThemeIconToggle } from "@/components/ui/theme-toggle";
import { CommandPaletteTrigger } from "@/components/ui/command-palette";
import { DocumentLang } from "@/components/ui/document-lang";
import { FeedbackWidget } from "@/components/ui/feedback-widget";
import { NoticeGate } from "@/components/privacy/NoticeGate";
import { NoPermissionNotice } from "@/components/ui/no-permission-notice";

// PERF: Lazy load heavy overlay components
const AgentChatPanel = dynamic(
  () => import("@/components/ui/agent-chat-panel").then((mod) => mod.AgentChatPanel),
  { ssr: false }
);
const CommandPalette = dynamic(
  () => import("@/components/ui/command-palette").then((mod) => mod.CommandPalette),
  { ssr: false }
);
import {
  Menu, X, Clock, CheckCircle, AlertCircle, Loader2, LogOut, Building2,
  ChevronDown, Zap, CreditCard,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useJobs, useAnomalies } from "@/hooks/useCFO";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { hiddenNavItems, isViewerRefusedPage, visibleNavGroups } from "@/lib/nav-focus";
import { EXPERIMENTAL_GROUP, NAV_GROUPS, isExperimentalHref } from "@/lib/nav-items";
import { isReadOnlyViewer } from "@/lib/roles";
import { usePlatformOperator } from "@/hooks/usePlatformOperator";
import { useI18n } from "@/hooks/useI18n";
import { usePlan } from "@/hooks/usePlan";
import { codeLabel } from "@/lib/i18n/codes";
import { useWaitingCounts } from "@/hooks/useWaitingCounts";
import { useNoCompanyYet } from "@/hooks/useNoCompanyYet";
import { recentAnalyses } from "@/lib/recent-analyses";
import { APP_HOME, RECENT_ANALYSIS_ROUTE, WEEK_PRINT_ROUTE, WEEK_ROUTE } from "@/lib/routes";
import { PrintHeader } from "@/components/shell/PrintHeader";

/** One line on every experimental screen: what is read here is an assumption, not the weekly summary. */
function ExperimentalNotice() {
  const { t } = useI18n();
  return (
    <p role="note" data-testid="experimental-notice" className="border-b border-amber-300/60 bg-amber-50 px-4 py-2 text-sm text-amber-900 dark:bg-amber-950/30 dark:text-amber-200">
      {t.menu.experimentalNotice}
    </p>
  );
}

// Flat list for helpers
const allNavItems = NAV_GROUPS.flatMap((g) => g.items);

const STATUS_CONFIG = {
  completed:       { icon: CheckCircle, className: "text-success" },
  failed:          { icon: AlertCircle, className: "text-destructive" },
  pending:         { icon: Loader2,     className: "text-primary animate-spin" },
  ingesting:       { icon: Loader2,     className: "text-primary animate-spin" },
  analyzing:       { icon: Loader2,     className: "text-primary animate-spin" },
  awaiting_review: { icon: Clock,       className: "text-warning" },
} as const;

// ── User menu ─────────────────────────────────────────────────────────────────

function UserMenu() {
  const { data: session } = useSession();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);

  if (!session) return null;

  const initials = session.user.name
    ? session.user.name.split(" ").map((n: string) => n[0]).join("").slice(0, 2).toUpperCase()
    : session.user.email.slice(0, 2).toUpperCase();

  return (
    <div className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        className={cn(
          "flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs transition-colors",
          "hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        )}
        aria-haspopup="true"
        aria-expanded={open}
        aria-label={t.shell.userMenu}
      >
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary/15 text-[11px] font-bold text-foreground ring-1 ring-primary/20">
          {initials}
        </span>
        <span className="hidden max-w-[90px] truncate text-xs text-foreground/80 sm:block">
          {session.user.name ?? session.user.email}
        </span>
        <ChevronDown className={cn("h-3 w-3 text-muted-foreground transition-transform", open && "rotate-180")} aria-hidden="true" />
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} aria-hidden="true" />
          <div className="absolute right-0 top-full z-20 mt-1.5 w-56 rounded-xl border border-border bg-card shadow-xl shadow-black/20">
            {/* User info */}
            <div className="border-b border-border px-3 py-3">
              <div className="flex items-center gap-2.5">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-xs font-bold text-foreground">
                  {initials}
                </span>
                <div className="min-w-0">
                  <p className="truncate text-xs font-semibold text-foreground">
                    {session.user.name ?? session.user.email}
                  </p>
                  <p className="truncate text-[11px] text-muted-foreground">{session.user.email}</p>
                </div>
              </div>
              <span className="mt-2 inline-flex items-center rounded-md border border-border bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                {codeLabel(t, "role", session.user.role)}
              </span>
            </div>

            <div className="py-1">
              <Link
                href="/settings/workspace"
                onClick={() => setOpen(false)}
                className="flex items-center gap-2 px-3 py-2 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
                {t.shell.workspaceSettings}
              </Link>
              <Link
                href="/billing"
                onClick={() => setOpen(false)}
                className="flex items-center gap-2 px-3 py-2 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                <CreditCard className="h-3.5 w-3.5" aria-hidden="true" />
                {t.shell.billing}
              </Link>
            </div>

            <div className="border-t border-border py-1">
              <button
                onClick={() => signOut({ callbackUrl: "/auth/login" })}
                className="flex w-full items-center gap-2 px-3 py-2 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-destructive"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                {t.shell.signOut}
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function JobStatusIcon({ status }: { status: string }) {
  const cfg = STATUS_CONFIG[status as keyof typeof STATUS_CONFIG] ?? {
    icon: Clock, className: "text-muted-foreground",
  };
  const Icon = cfg.icon;
  return <Icon className={cn("h-3 w-3 shrink-0", cfg.className)} aria-hidden="true" />;
}

// ── Sidebar content ───────────────────────────────────────────────────────────

function SidebarContent({
  pathname,
  jobId,
  onNavigate,
}: {
  pathname: string;
  jobId: string | null;
  onNavigate?: () => void;
}) {
  const { data: jobs } = useJobs();
  const recent = recentAnalyses(jobs, jobId);
  const { data: anomalyData } = useAnomalies(jobId);
  const anomalyCritical = anomalyData?.critical ?? 0;
  // Decisions waiting for this person (held analyses, rows, matches, plan changes): one badge on the approvals entry.
  const noCompany = useNoCompanyYet(); // the operator page for an operator with no company: nothing waits
  const waiting = useWaitingCounts(!noCompany);
  const { hasTrPack, focusMode, sizeProfile } = useOrgSettings();
  const { planName, checkoutAvailable } = usePlan();
  const { t, locale } = useI18n();

  function navHref(href: string) {
    if (jobId && href !== "/upload") return `${href}?job=${jobId}`;
    return href;
  }

  const activeBase = pathname === "/" ? "/" : `/${pathname.split("/")[1]}`;

  const { data: session } = useSession();
  const isOperator = usePlatformOperator();
  const navOptions = { hasTrPack, focusMode, sizeProfile, role: session?.user?.role, isOperator };
  // A read-only member (an invited accountant) is offered no plan upgrade and no list of other analyses.
  const readOnly = isReadOnlyViewer(session?.user?.role);
  const groups = visibleNavGroups(NAV_GROUPS, navOptions);
  // Focus mode hides entries from the menu, never from the product: they wait under "Daha fazla".
  const more = focusMode ? hiddenNavItems(NAV_GROUPS, navOptions) : [];
  const mainGroups = groups.filter((group) => group.label !== EXPERIMENTAL_GROUP);
  const experimentalGroups = groups.filter((group) => group.label === EXPERIMENTAL_GROUP);

  const entry = (navItem: (typeof allNavItems)[number]) => {
    const { href, labelKey, icon: Icon } = navItem;
    const isActive = activeBase === href || (href !== "/" && pathname.startsWith(href));
    return (
      <Link
        key={href}
        href={navHref(href)}
        onClick={onNavigate}
        className={cn(
          "group relative flex min-h-[44px] items-center gap-2.5 rounded-lg px-3 py-2 text-[14.5px]",
          "transition-[color,background-color] duration-150 ease-out",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          isActive
            ? "bg-foreground font-semibold text-background"
            : "font-normal text-muted-foreground hover:bg-muted hover:text-foreground"
        )}
        aria-current={isActive ? "page" : undefined}
      >
        <Icon className="h-4 w-4 shrink-0 text-current opacity-90" aria-hidden="true" />
        <span className="flex-1 truncate">{t.menu.items[labelKey]}</span>
        {href === "/onay" && waiting.total > 0 && (
          <span
            className="tc-mono rounded-full bg-[color:var(--tc-ember)] px-1.5 py-0.5 text-[10px] font-bold text-white"
            aria-label={t.heldAnalysis.queues.badge.replace("{n}", String(waiting.total))}
          >
            {waiting.total}
          </span>
        )}
        {href === "/anomalies" && anomalyCritical > 0 && (
          <span
            className="rounded-full bg-destructive px-1.5 py-0.5 text-[10px] font-bold text-destructive-foreground"
            aria-label={t.shell.criticalAnomalies.replace("{n}", String(anomalyCritical))}
          >
            {anomalyCritical}
          </span>
        )}
      </Link>
    );
  };

  const renderGroup = (group: (typeof groups)[number], first: boolean) => {
    const hasCurrentPage = group.items.some(({ href }) => activeBase === href || (href !== "/" && pathname.startsWith(href)));
    return (
      <details key={group.label} className="group/nav mb-1" open={hasCurrentPage || first}>
        <summary className="tc-eyebrow mx-2 flex min-h-[36px] cursor-pointer list-none items-center justify-between rounded-md px-2 text-[10px] text-muted-foreground transition-colors hover:text-foreground [&::-webkit-details-marker]:hidden">
          <span>{t.menu.groups[group.label].toLocaleUpperCase(locale)}</span>
          <ChevronDown className="h-3 w-3 transition-transform group-open/nav:rotate-180" aria-hidden="true" />
        </summary>
        <div className="space-y-0.5 px-2 pb-1">{group.items.map(entry)}</div>
      </details>
    );
  };

  return (
    <div className="flex h-full flex-col">
      {/* Sidebar header */}
      <div className="flex h-16 shrink-0 items-center px-5">
        <Link href={APP_HOME} className="rounded-md text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" aria-label={t.shell.homeAria.replace("{name}", t.product.name)}>
          <Logo size="md" />
        </Link>
      </div>

      {/* Nav groups */}
      <nav
        className="flex-1 overflow-y-auto py-3"
        aria-label={t.shell.mainNav}
        style={{ scrollbarWidth: "none" }}
      >
        {mainGroups.map((group, index) => renderGroup(group, index === 0))}

        {more.length > 0 && (
          <details className="group/nav mb-1" open={more.some(({ href }) => pathname.startsWith(href))}>
            <summary className="tc-eyebrow mx-2 flex min-h-[36px] cursor-pointer list-none items-center justify-between rounded-md px-2 text-[10px] text-muted-foreground transition-colors hover:text-foreground [&::-webkit-details-marker]:hidden">
              <span>{t.menu.more.toLocaleUpperCase(locale)}</span>
              <ChevronDown className="h-3 w-3 transition-transform group-open/nav:rotate-180" aria-hidden="true" />
            </summary>
            <div className="space-y-0.5 px-2 pb-1">{more.map(entry)}</div>
          </details>
        )}

        {/* The one collapsed group at the bottom: screens the weekly promise does not cover. */}
        {experimentalGroups.map((group) => renderGroup(group, false))}

        {/* Recent analyses */}
        {!readOnly && recent.length > 0 && (
          <div className="mb-2 mt-4 px-2">
            <p className="tc-eyebrow mb-1 px-3 text-[10px] text-muted-foreground">
              {t.shell.recentAnalyses}
            </p>
            <div className="space-y-0.5">
              {recent.map((job) => {
                const isActive = jobId === job.job_id;
                return (
                  <Link
                    key={job.job_id}
                    href={`${RECENT_ANALYSIS_ROUTE}?job=${job.job_id}`}
                    onClick={onNavigate}
                    className={cn(
                      "flex items-center gap-2 rounded-lg px-3 py-1.5 transition-colors",
                      "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      isActive ? "bg-muted" : "hover:bg-muted"
                    )}
                    title={job.filename}
                  >
                    {job.unreadable ? (
                      <Clock className="h-3 w-3 shrink-0 text-muted-foreground" aria-hidden="true" />
                    ) : (
                      <JobStatusIcon status={job.status} />
                    )}
                    <span className={cn(
                      "flex-1 truncate text-xs",
                      isActive ? "font-medium text-foreground" : "text-muted-foreground"
                    )}>
                      {job.filename}
                    </span>
                    {job.unreadable && (
                      <span className="shrink-0 text-[10px] text-muted-foreground">{t.shell.unreadableTag}</span>
                    )}
                  </Link>
                );
              })}
            </div>
          </div>
        )}
      </nav>

      {/* Sidebar footer: an upgrade prompt only where an upgrade can be bought; otherwise just the plan's name. */}
      <div className="shrink-0 border-t border-border p-3">
        {!checkoutAvailable || readOnly ? (
          planName && (
            <p className="px-1 text-[11px] text-muted-foreground" data-testid="sidebar-plan">
              {t.shell.planChip.replace("{plan}", planName)}
            </p>
          )
        ) : (
        <Link
          href="/billing"
          className="flex min-h-[44px] items-center gap-2.5 rounded-lg border border-border px-3 py-2 transition-colors hover:bg-muted"
        >
          <Zap className="h-4 w-4 text-primary" aria-hidden="true" />
          <div className="min-w-0">
            <p className="text-xs font-semibold text-foreground">{t.shell.upgradePlan}</p>
            <p className="text-[10px] text-muted-foreground">{t.shell.upgradeHint}</p>
          </div>
        </Link>
        )}
      </div>
    </div>
  );
}

// ── Breadcrumb ────────────────────────────────────────────────────────────────

function Breadcrumb({ pathname }: { pathname: string }) {
  const { t } = useI18n();
  const activeBase = pathname === "/" ? "/" : `/${pathname.split("/")[1]}`;
  const current = allNavItems.find((item) => item.href === activeBase || item.href === pathname);
  if (!current || pathname === "/") return null;

  return (
    <nav aria-label={t.shell.breadcrumb} className="hidden items-center gap-1.5 text-xs text-muted-foreground sm:flex">
      <Link href={APP_HOME} className="transition-colors hover:text-foreground">
        {t.menu.items.dashboard}
      </Link>
      <span aria-hidden="true">/</span>
      <span className="font-medium text-foreground">{t.menu.items[current.labelKey]}</span>
    </nav>
  );
}

// ── Layout ────────────────────────────────────────────────────────────────────

// The app is not rendered at all while a current privacy-notice version is unaccepted (`NoticeGate`).
export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  // The weekly summary's print view is the paper itself: no menu, top bar, chat or overlays around it.
  if (usePathname() === WEEK_PRINT_ROUTE) {
    return <NoticeGate><DocumentLang />{children}</NoticeGate>;
  }
  return (
    <NoticeGate>
      <DashboardShell>{children}</DashboardShell>
    </NoticeGate>
  );
}

function DashboardShell({
  children,
}: {
  children: React.ReactNode;
}) {
  const { t } = useI18n();
  // The floating assistant calls a language model: it is drawn only where one runs here.
  const { aiEnabled, focusMode, loading: orgLoading } = useOrgSettings();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const jobId = searchParams.get("job");
  const [mobileOpen, setMobileOpen] = useState(false);
  const { data: session } = useSession();
  const refused = isViewerRefusedPage(session?.user?.role, pathname);
  // A pilot company (focus mode) is not offered the experimental screens by address either: they rest on assumptions
  // the pilot does not promise. Until the company's settings are known nothing of them is drawn, so no request leaves.
  const closedInPilot = !refused && isExperimentalHref(pathname) && (orgLoading || focusMode);

  return (
    <div className="flex min-h-screen bg-background print:block print:min-h-0">
      <DocumentLang />

      {/* Desktop sidebar */}
      <aside
        className="dark hidden w-64 shrink-0 border-r border-border bg-background text-foreground print:!hidden lg:flex lg:flex-col"
        aria-label={t.shell.sidebarNav}
      >
        <SidebarContent pathname={pathname} jobId={jobId} />
      </aside>

      {/* Mobile overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-background/80 backdrop-blur lg:hidden"
          aria-hidden="true"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Mobile drawer */}
      <aside
        className={cn(
          "dark fixed inset-y-0 left-0 z-50 flex w-72 flex-col border-r border-border bg-background text-foreground print:hidden",
          "transition-transform duration-200 ease-out lg:hidden",
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        )}
        aria-label={t.shell.mobileNav}
      >
        <button
          onClick={() => setMobileOpen(false)}
          className="absolute right-3 top-3 rounded-md p-1 text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          aria-label={t.shell.closeMenu}
        >
          <X className="h-4 w-4" />
        </button>
        <SidebarContent pathname={pathname} jobId={jobId} onNavigate={() => setMobileOpen(false)} />
      </aside>

      {/* Main content */}
      <div className="flex min-w-0 flex-1 flex-col">

        {/* Demo/onboarding banners */}
        {process.env.NEXT_PUBLIC_DEMO_MODE === "true" && <DemoBanner />}
        <div className="print:hidden"><OnboardingBanner /></div>

        {/* Top bar */}
        <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-3 border-b border-border bg-background/90 px-4 backdrop-blur-md print:hidden sm:px-5">

          {/* Mobile hamburger */}
          <button
            onClick={() => setMobileOpen(true)}
            className="rounded-md p-1.5 text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:hidden"
            aria-label={t.shell.openMenu}
          >
            <Menu className="h-4 w-4" />
          </button>

          {/* Logo (mobile only — desktop sidebar has it) */}
          <Link href={APP_HOME} className="flex items-center lg:hidden">
            <Logo size="sm" />
          </Link>

          {/* Breadcrumb (desktop) */}
          <div className="hidden flex-1 lg:block">
            <Breadcrumb pathname={pathname} />
          </div>

          {/* Command palette trigger */}
          <div className="flex flex-1 justify-center px-4 lg:flex-none lg:justify-start">
            <CommandPaletteTrigger className="w-full max-w-xs" />
          </div>

          {/* Right actions */}
          <div className="ml-auto flex items-center gap-1.5">
            <div className="hidden sm:block">
              <SystemStatusWidget variant="inline" />
            </div>
            <FeedbackWidget jobId={jobId} />
            <ThemeIconToggle />
            <NotificationBell />
            <OrgSwitcher />
            <UserMenu />
          </div>
        </header>

        {/* Whose paper this is and the day it was printed; on paper only, and outside <main> so no page query meets it twice. */}
        <div className="px-5 print:px-0"><PrintHeader /></div>

        {/* Page content. The chat button floats over the bottom right corner: room is left under it and, on a phone,
            beside it, so the last column of a list (the amounts) is never behind it. */}
        <main className="flex-1 overflow-auto pb-24 pr-16 print:overflow-visible print:pb-0 print:pr-0 lg:pr-0">
          {isExperimentalHref(pathname) && !closedInPilot && <ExperimentalNotice />}
          {closedInPilot ? (
            orgLoading ? null : (
              <div className="space-y-3 p-5" data-testid="closed-in-pilot-page">
                <p className="text-sm">{t.menu.closedInPilot}</p>
                <Link href={WEEK_ROUTE} className="inline-block text-sm font-medium text-primary underline-offset-4 hover:underline">{t.roleGate.backToWeek}</Link>
              </div>
            )
          ) : refused ? (
            <div className="space-y-3 p-5" data-testid="viewer-refused-page">
              <NoPermissionNotice />
              <Link href={WEEK_ROUTE} className="inline-block text-sm font-medium text-primary underline-offset-4 hover:underline">{t.roleGate.backToWeek}</Link>
            </div>
          ) : children}
        </main>

        {/* Global overlays */}
        <CommandPalette />
        {aiEnabled === true && <AgentChatPanel agentFilter="all" agentLabel={`${brand.name} AI`} />}
      </div>
    </div>
  );
}
