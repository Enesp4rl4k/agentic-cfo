"use client";

import { useOrgSettings } from "@/hooks/useOrgSettings";
import { usePlan } from "@/hooks/usePlan";
import { useState, FormEvent } from "react";
import Link from "next/link";
import { useSession } from "next-auth/react";
import {
  Building2,
  Users,
  Mail,
  Trash2,
  Loader2,
  Check,
  Crown,
  Shield,
  Eye,
  UserPlus,
  Bell,
  Send,
  AlertTriangle,
  Link2,
} from "lucide-react";
import { cn } from "@/lib/utils";
import {
  useNotificationPreferences,
  useUpdatePreferences,
  useTestSlack,
} from "@/hooks/useNotifications";
import { rebuildSemantic } from "@/lib/api/semantic";
import { useI18n } from "@/hooks/useI18n";
import { InviteLinkNotice } from "@/components/org/InviteLinkNotice";
import { AccountantInviteCard } from "@/components/org/AccountantInviteCard";
import { BriefingRecipientsCard } from "@/components/org/BriefingRecipientsCard";
import { MaterialityCard } from "@/components/org/MaterialityCard";
import { IpAllowListCard } from "@/components/org/IpAllowListCard";
import { DeliveryStatusCard } from "@/components/org/DeliveryStatusCard";
import { SizeProfileCard } from "@/components/org/SizeProfileCard";
import { BaseCurrencyCard } from "@/components/org/BaseCurrencyCard";
import { BASE_CURRENCY_OPTIONS } from "@/lib/baseCurrencies";
import { PageHead } from "@/components/brand-app/PageHead";
import { OodaFooter } from "@/components/brand-app/OodaFooter";
import type { MessageTree } from "@/lib/i18n";
import { invitableRoles } from "@/lib/roles";
import { orgDisplayName } from "@/lib/org-name";
import { CurrencyChangeDialog, type CurrencyChange } from "@/components/org/CurrencyChangeDialog";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type Member = {
  user_id: string;
  email: string;
  full_name: string | null;
  role: string;
  is_active: boolean;
  last_login_at: string | null;
};

type Invite = {
  invite_id: string;
  email: string;
  role: string;
  expires_at: string;
  created_at: string;
};

type OrgData = {
  org_id: string;
  name: string;
  slug: string;
  plan: string;
  max_members: number;
  member_count: number;
  country_code?: string;
  base_currency?: string;
  /** False while `base_currency` is only the column default: nobody has confirmed it. */
  base_currency_confirmed?: boolean;
  locale?: string;
  regional_packs?: string[];
  focus_mode?: boolean;
};

const LOCALE_OPTIONS = ["en-US", "en-GB", "tr-TR", "de-DE"] as const;
const COUNTRY_OPTIONS = ["US", "GB", "TR", "DE", "AE", "SG"] as const;

// ── Role badge ────────────────────────────────────────────────────────────────

type Roles = MessageTree["settingsWorkspace"]["roles"];

function roleLabel(role: string, roles: Roles): string {
  return roles[role as keyof Roles] ?? role;
}

function RoleBadge({ role }: { role: string }) {
  const { t } = useI18n();
  const roles = t.settingsWorkspace.roles;
  const cfg: Record<string, { cls: string; icon: React.ElementType }> = {
    owner:   { cls: "bg-amber-950/30 text-amber-400 ring-amber-500/20",  icon: Crown  },
    admin:   { cls: "bg-mapblue-950/30 text-mapblue-400 ring-mapblue-500/20",     icon: Shield },
    cfo:     { cls: "bg-brass-950/30 text-brass-400 ring-brass-500/20", icon: Shield },
    analyst: { cls: "bg-muted text-muted-foreground ring-border",         icon: Users  },
    viewer:  { cls: "bg-muted text-muted-foreground ring-border",         icon: Eye    },
  };
  const c = cfg[role] ?? cfg.analyst;
  const Icon = c.icon;
  return (
    <span className={cn("inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset", c.cls)}>
      <Icon className="h-3 w-3" aria-hidden="true" />
      {roleLabel(role, roles)}
    </span>
  );
}

// ── Alert Preferences Panel ───────────────────────────────────────────────────

function AlertPreferencesPanel() {
  const { t } = useI18n();
  const ws = t.settingsWorkspace;
  const { data: prefs, isLoading } = useNotificationPreferences();
  const updatePrefs = useUpdatePreferences();
  const testSlack = useTestSlack();

  const [slackWebhook, setSlackWebhook] = useState("");
  const [slackChannel, setSlackChannel] = useState("");
  const [emailList, setEmailList] = useState("");
  const [minSeverity, setMinSeverity] = useState<"info" | "warning" | "critical">("warning");
  const [dailyDigest, setDailyDigest] = useState(false);
  const [initialized, setInitialized] = useState(false);

  // Populate form when prefs load
  if (prefs && !initialized) {
    setSlackWebhook(prefs.slack_webhook_url ?? "");
    setSlackChannel(prefs.slack_channel ?? "");
    setEmailList((prefs.email_recipients ?? []).join(", "));
    setMinSeverity(prefs.min_severity ?? "warning");
    setDailyDigest(prefs.daily_digest_enabled ?? false);
    setInitialized(true);
  }

  function handleSave(e: FormEvent) {
    e.preventDefault();
    const emailRecipients = emailList
      .split(",")
      .map((e) => e.trim())
      .filter(Boolean);

    const channels: string[] = ["dashboard"];
    if (slackWebhook) channels.push("slack");
    if (emailRecipients.length > 0) channels.push("email");

    updatePrefs.mutate({
      slack_webhook_url: slackWebhook || null,
      slack_channel:     slackChannel || null,
      email_recipients:  emailRecipients,
      min_severity:      minSeverity,
      daily_digest_enabled: dailyDigest,
      channels,
    });
  }

  function handleTestSlack() {
    testSlack.mutate();
  }

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        {ws.alerts.loading}
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-border bg-card p-4 space-y-4">
      <div className="flex items-center gap-2">
        <Bell className="h-4 w-4 text-primary" aria-hidden="true" />
        <h2 className="tc-display text-[22px] leading-tight">{ws.alerts.title}</h2>
      </div>

      <form onSubmit={handleSave} className="space-y-4">
        {/* Slack */}
        <div className="rounded-md border border-border bg-muted/20 p-4 space-y-3">
          <div className="flex items-center gap-2">
            <div className="flex h-6 w-6 items-center justify-center rounded bg-[#4A154B]">
              <Link2 className="h-3.5 w-3.5 text-white" aria-hidden="true" />
            </div>
            <h3 className="text-sm font-medium">{ws.alerts.slack.title}</h3>
          </div>
          <p className="text-xs text-muted-foreground">
            {ws.alerts.slack.body}{" "}
            <a
              href="https://api.slack.com/messaging/webhooks"
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary underline"
            >
              {ws.alerts.slack.howto}
            </a>
          </p>
          <div className="space-y-2">
            <div>
              <label htmlFor="slack-webhook" className="mb-1 block text-xs font-medium">
                {ws.alerts.slack.webhookLabel}
              </label>
              <input
                id="slack-webhook"
                type="url"
                value={slackWebhook}
                onChange={(e) => setSlackWebhook(e.target.value)}
                placeholder={ws.alerts.slack.webhookPlaceholder}
                className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
              />
            </div>
            <div>
              <label htmlFor="slack-channel" className="mb-1 block text-xs font-medium">
                {ws.alerts.slack.channelLabel}
              </label>
              <input
                id="slack-channel"
                type="text"
                value={slackChannel}
                onChange={(e) => setSlackChannel(e.target.value)}
                placeholder={ws.alerts.slack.channelPlaceholder}
                className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
              />
            </div>
            {slackWebhook && (
              <button
                type="button"
                onClick={handleTestSlack}
                disabled={testSlack.isPending}
                className="flex items-center gap-1.5 rounded border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted transition-colors disabled:opacity-50"
              >
                {testSlack.isPending ? (
                  <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                ) : (
                  <Send className="h-3 w-3" aria-hidden="true" />
                )}
                {ws.alerts.slack.test}
              </button>
            )}
            {testSlack.isSuccess && (
              <p className="flex items-center gap-1 text-xs text-emerald-400">
                <Check className="h-3 w-3" aria-hidden="true" />
                {ws.alerts.slack.testSent}
              </p>
            )}
            {testSlack.isError && (
              <p className="flex items-center gap-1 text-xs text-destructive">
                <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                {ws.alerts.slack.testFailed}
              </p>
            )}
          </div>
        </div>

        {/* Email */}
        <div className="space-y-2">
          <label htmlFor="email-list" className="block text-xs font-medium">
            {ws.alerts.email.label}
          </label>
          <input
            id="email-list"
            type="text"
            value={emailList}
            onChange={(e) => setEmailList(e.target.value)}
            placeholder={ws.alerts.email.placeholder}
            className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
          />
          <p className="text-[10px] text-muted-foreground">{ws.alerts.email.hint}</p>
        </div>

        {/* Min severity */}
        <div className="space-y-2">
          <label className="block text-xs font-medium">{ws.alerts.severity.label}</label>
          <div className="flex gap-2">
            {(["info", "warning", "critical"] as const).map((level) => (
              <button
                key={level}
                type="button"
                onClick={() => setMinSeverity(level)}
                className={cn(
                  "rounded-md border px-3 py-1.5 text-xs font-medium capitalize transition-colors",
                  minSeverity === level
                    ? level === "critical"
                      ? "border-red-500/50 bg-red-500/10 text-red-400"
                      : level === "warning"
                      ? "border-amber-500/50 bg-amber-500/10 text-amber-400"
                      : "border-blue-500/50 bg-blue-500/10 text-blue-400"
                    : "border-border text-muted-foreground hover:bg-muted/30"
                )}
              >
                {ws.alerts.severity[level]}
              </button>
            ))}
          </div>
          <p className="text-[10px] text-muted-foreground">
            {ws.alerts.severity.hint}
          </p>
        </div>

        {/* Daily digest */}
        <label className="flex cursor-pointer items-center gap-3">
          <div
            role="switch"
            aria-checked={dailyDigest}
            onClick={() => setDailyDigest((v) => !v)}
            className={cn(
              "relative h-5 w-9 rounded-full transition-colors",
              dailyDigest ? "bg-primary" : "bg-muted"
            )}
          >
            <span
              className={cn(
                "absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform",
                dailyDigest ? "translate-x-4" : "translate-x-0.5"
              )}
            />
          </div>
          <div>
            <p className="text-sm font-medium">{ws.alerts.digest.title}</p>
            <p className="text-[10px] text-muted-foreground">{ws.alerts.digest.body}</p>
          </div>
        </label>

        {/* Save button */}
        <div className="flex items-center gap-3 pt-1">
          <button
            type="submit"
            disabled={updatePrefs.isPending}
            className="flex items-center gap-1.5 rounded bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50 transition-opacity"
          >
            {updatePrefs.isPending && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
            {ws.alerts.save}
          </button>
          {updatePrefs.isSuccess && (
            <span className="flex items-center gap-1 text-xs text-emerald-400">
              <Check className="h-3 w-3" aria-hidden="true" />
              {ws.alerts.saved}
            </span>
          )}
          {updatePrefs.isError && (
            <span className="text-xs text-destructive">{ws.alerts.saveFailed}</span>
          )}
        </div>
      </form>
    </div>
  );
}

// ── Locale & regional packs ───────────────────────────────────────────────────

function LocaleSettingsPanel({
  org,
  isAdmin,
  headers,
  onUpdated,
}: {
  org: OrgData;
  isAdmin: boolean;
  headers: () => Promise<Record<string, string>>;
  onUpdated: (next: OrgData) => void;
}) {
  const { t } = useI18n();
  const { refresh, focusMode } = useOrgSettings();
  const ws = t.settingsWorkspace;
  const [locale, setLocale] = useState(org.locale ?? "en-US");
  const [currency, setCurrency] = useState(org.base_currency ?? "USD");
  const [country, setCountry] = useState(org.country_code ?? "US");
  const [trPack, setTrPack] = useState((org.regional_packs ?? []).includes("tr"));
  const [focus, setFocus] = useState(Boolean(org.focus_mode));
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<"ok" | "err" | null>(null);
  const [pendingChange, setPendingChange] = useState<CurrencyChange | null>(null);

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    await save(false);
  }

  async function save(acknowledged: boolean) {
    if (!isAdmin) return;
    setSaving(true);
    setSaveMsg(null);
    try {
      const packs = trPack ? ["tr"] : [];
      // The company currency decides how every currency-less document is read: changing it is a decision
      // (owner or admin, recorded), not a field of the generic update. When existing figures would leave the
      // headline, the person is told first and says yes (the server refuses without it).
      if (currency !== (org.base_currency ?? "USD")) {
        if (!acknowledged) {
          const check = await fetch(`${API_BASE}/api/v1/org/base-currency?to=${encodeURIComponent(currency)}`, {
            headers: await headers(),
          });
          if (!check.ok) throw new Error(t.decisionGuards.currencyChange.checkFailed);
          const impact = (await check.json())?.data?.change;
          if (impact?.needs_confirmation) {
            setPendingChange({ from: impact.from, to: impact.to, rows: impact.rows_left_out, fromChosen: impact.from_confirmed });
            return;
          }
        }
        const confirmed = await fetch(`${API_BASE}/api/v1/org/base-currency`, {
          method: "POST",
          headers: await headers(),
          body: JSON.stringify({ currency, acknowledge_change: acknowledged }),
        });
        if (!confirmed.ok) throw new Error(ws.locale.saveFailed);
      }
      const res = await fetch(`${API_BASE}/api/v1/org/me`, {
        method: "PATCH",
        headers: await headers(),
        body: JSON.stringify({
          locale,
          country_code: country,
          regional_packs: packs,
          // Only a changed switch is a choice; sending it on every save would pin the menu against a size profile.
          ...(focus === Boolean(org.focus_mode) ? {} : { focus_mode: focus }),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail ?? ws.locale.saveFailed);
      onUpdated({
        ...org,
        ...(data.data ?? {}),
        locale,
        base_currency: currency,
        country_code: country,
        regional_packs: packs,
        focus_mode: focus,
        member_count: org.member_count,
      });
      // The menu reads the organisation from the shared query, not from this form.
      await refresh();
      setSaveMsg("ok");
    } catch {
      setSaveMsg("err");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="rounded-lg border border-border bg-card p-4 space-y-4">
      <div>
        <h2 className="tc-display text-[22px] leading-tight">{ws.locale.title}</h2>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {ws.locale.subtitle}
        </p>
      </div>
      <CurrencyChangeDialog
        change={pendingChange}
        busy={saving}
        onCancel={() => setPendingChange(null)}
        onConfirm={() => { setPendingChange(null); void save(true); }}
      />
      <form onSubmit={handleSave} className="grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="org-locale" className="mb-1 block text-xs font-medium">{ws.locale.localeLabel}</label>
          <select
            id="org-locale"
            value={locale}
            disabled={!isAdmin}
            onChange={(e) => setLocale(e.target.value)}
            className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring disabled:opacity-50"
          >
            {/* A pilot company (focus mode) is offered Turkish and what it has now: the other languages are not part of the pilot. */}
            {LOCALE_OPTIONS.filter((o) => !focusMode || o === "tr-TR" || o === org.locale).map((o) => (
              <option key={o} value={o}>{ws.localeOptions[o]}</option>
            ))}
          </select>
        </div>
        {org.base_currency_confirmed !== false && <div>
          <label htmlFor="org-currency" className="mb-1 block text-xs font-medium">{ws.locale.currencyLabel}</label>
          <select
            id="org-currency"
            value={currency}
            disabled={!isAdmin}
            onChange={(e) => setCurrency(e.target.value)}
            className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring disabled:opacity-50"
          >
            {BASE_CURRENCY_OPTIONS.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>}
        <div>
          <label htmlFor="org-country" className="mb-1 block text-xs font-medium">{ws.locale.countryLabel}</label>
          <select
            id="org-country"
            value={country}
            disabled={!isAdmin}
            onChange={(e) => setCountry(e.target.value)}
            className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring disabled:opacity-50"
          >
            {COUNTRY_OPTIONS.map((o) => (
              <option key={o} value={o}>{ws.countries[o]}</option>
            ))}
          </select>
        </div>
        <label className="flex cursor-pointer items-center gap-3 sm:col-span-2">
          <div
            role="switch"
            aria-checked={trPack}
            aria-disabled={!isAdmin}
            onClick={() => isAdmin && setTrPack((v) => !v)}
            className={cn(
              "relative h-5 w-9 rounded-full transition-colors",
              trPack ? "bg-primary" : "bg-muted",
              !isAdmin && "opacity-50"
            )}
          >
            <span
              className={cn(
                "absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform",
                trPack ? "translate-x-4" : "translate-x-0.5"
              )}
            />
          </div>
          <div>
            <p className="text-sm font-medium">{ws.locale.trPackTitle}</p>
            <p className="text-[10px] text-muted-foreground">
              {ws.locale.trPackBody}
            </p>
          </div>
        </label>
        <div className="flex items-center gap-3 sm:col-span-2">
          <button
            type="button"
            role="switch"
            id="org-focus-mode"
            aria-checked={focus}
            aria-labelledby="org-focus-mode-title"
            disabled={!isAdmin}
            onClick={() => setFocus((v) => !v)}
            className={cn(
              "relative h-5 w-9 shrink-0 rounded-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              focus ? "bg-primary" : "bg-muted",
              !isAdmin && "opacity-50"
            )}
          >
            <span
              className={cn(
                "absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform",
                focus ? "translate-x-4" : "translate-x-0.5"
              )}
            />
          </button>
          <div>
            <p id="org-focus-mode-title" className="text-sm font-medium">{ws.locale.focusTitle}</p>
            <p className="text-[10px] text-muted-foreground">{ws.locale.focusBody}</p>
          </div>
        </div>
        {isAdmin && (
          <div className="flex items-center gap-3 sm:col-span-2">
            <button
              type="submit"
              disabled={saving}
              className="flex items-center gap-1.5 rounded bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
            >
              {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
              {ws.locale.save}
            </button>
            {saveMsg === "ok" && (
              <span className="flex items-center gap-1 text-xs text-emerald-400">
                <Check className="h-3 w-3" aria-hidden="true" />
                {ws.locale.saved}
              </span>
            )}
            {saveMsg === "err" && (
              <span className="text-xs text-destructive">{ws.locale.saveFailed}</span>
            )}
          </div>
        )}
      </form>
    </div>
  );
}

function SemanticModelPanel({ isAdmin }: { isAdmin: boolean }) {
  const { t } = useI18n();
  const ws = t.settingsWorkspace;
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  async function handleRebuild() {
    setBusy(true);
    setMsg(null);
    try {
      const snap = await rebuildSemantic();
      setMsg(
        ws.semantic.rebuilt
          .replace("{count}", String(snap.metrics.length))
          .replace("{period}", snap.period.key)
      );
    } catch (err) {
      setMsg(err instanceof Error ? err.message : ws.semantic.rebuildFailed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <h2 className="tc-display text-[22px] leading-tight">{ws.semantic.title}</h2>
      <p className="mt-1 text-xs text-muted-foreground">
        {ws.semantic.subtitle}
      </p>
      <button
        type="button"
        disabled={!isAdmin || busy}
        onClick={() => void handleRebuild()}
        className="mt-3 inline-flex items-center gap-1.5 rounded bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
      >
        {busy && <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />}
        {ws.semantic.rebuild}
      </button>
      {msg && <p className="mt-2 text-xs text-muted-foreground">{msg}</p>}
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────────

/** What the invitation answer says about the mail: sent (live), recorded only (development), or not sent. */
function inviteSentText(
  data: { email: string; email_sent?: boolean; mail_delivery?: string; mail_notice?: string | null },
  words: { sent: string; notSent: string },
): string {
  if (data.mail_delivery === "dev_recorded" && data.mail_notice) return data.mail_notice;
  return data.email_sent ? words.sent.replace("{email}", data.email) : words.notSent;
}

export default function WorkspaceSettingsPage() {
  const { t, locale } = useI18n();
  const { planName } = usePlan();
  // The pilot company sends nothing out through this product: Slack, alert e-mail and the Monday bulletin are closed screens.
  const { focusMode: pilotMode } = useOrgSettings();
  const ws = t.settingsWorkspace;
  const dateTag = locale === "tr" ? "tr-TR" : "en-US";
  const { data: session } = useSession();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken;
  // What this inviter may grant (lib/roles.ts, mirrored from the backend); the server refuses the rest.
  const grantable = invitableRoles(session?.user?.role);

  const [org, setOrg]           = useState<OrgData | null>(null);
  const [members, setMembers]   = useState<Member[]>([]);
  const [invites, setInvites]   = useState<Invite[]>([]);
  const [loading, setLoading]   = useState(false);
  const [loaded, setLoaded]     = useState(false);
  const [error, setError]       = useState<string | null>(null);

  // Invite form
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole]   = useState("analyst");
  const [inviting, setInviting]       = useState(false);
  const [inviteError, setInviteError] = useState<string | null>(null);
  const [inviteNotice, setInviteNotice] = useState<string | null>(null);
  const [inviteLink, setInviteLink] = useState<{ url: string; headline: string } | null>(null);

  async function headers() {
    return {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    };
  }

  async function loadData() {
    setLoading(true);
    setError(null);
    try {
      const [orgRes, membersRes, invitesRes] = await Promise.all([
        fetch(`${API_BASE}/api/v1/org/me`,      { headers: await headers() }),
        fetch(`${API_BASE}/api/v1/org/members`, { headers: await headers() }),
        fetch(`${API_BASE}/api/v1/org/invites`, { headers: await headers() }),
      ]);

      if (orgRes.status === 400) {
        setError(ws.errors.noWorkspace);
        setLoaded(true);
        return;
      }

      const [orgData, membersData, invitesData] = await Promise.all([
        orgRes.json(),
        membersRes.json(),
        invitesRes.json(),
      ]);

      setOrg(orgData.data);
      setMembers(membersData.data?.members ?? []);
      setInvites(invitesData.data ?? []);
      setLoaded(true);
    } catch {
      setError(ws.errors.loadFailed);
    } finally {
      setLoading(false);
    }
  }

  // Load on first render
  if (!loaded && !loading && accessToken) void loadData();

  async function handleInvite(e: FormEvent) {
    e.preventDefault();
    if (!inviteEmail) return;
    setInviting(true);
    setInviteError(null);
    setInviteNotice(null);
    setInviteLink(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/org/invite`, {
        method: "POST",
        headers: await headers(),
        body: JSON.stringify({ email: inviteEmail, role: inviteRole }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail ?? ws.errors.inviteFailed);

      // Add to invites list
      setInvites((prev) => [
        {
          invite_id: data.data.invite_id,
          email:     data.data.email,
          role:      data.data.role,
          expires_at: data.data.expires_at,
          created_at: new Date().toISOString(),
        },
        ...prev,
      ]);

      // The link is only ever e-mailed to the invitee. When no mail will reach them (no sender, or the development
      // recorder) the API gives this administrator the link to pass on, and the page says the mail was not sent.
      setInviteLink(data.data.accept_url ? { url: String(data.data.accept_url), headline: data.data.email_sent ? String(data.data.mail_notice ?? "") : t.inviteLink.createdNotSent } : null);
      setInviteNotice(
        data.data.accept_url ? null : inviteSentText(data.data, ws.invite),
      );
      setInviteEmail("");
    } catch (err) {
      setInviteError(err instanceof Error ? err.message : ws.errors.generic);
    } finally {
      setInviting(false);
    }
  }

  async function cancelInvite(inviteId: string) {
    await fetch(`${API_BASE}/api/v1/org/invites/${inviteId}`, {
      method: "DELETE",
      headers: await headers(),
    });
    setInvites((prev) => prev.filter((i) => i.invite_id !== inviteId));
  }

  async function removeMember(userId: string) {
    const res = await fetch(`${API_BASE}/api/v1/org/members/${userId}`, {
      method: "DELETE",
      headers: await headers(),
    });
    if (res.ok) setMembers((prev) => prev.filter((m) => m.user_id !== userId));
  }

  const isAdmin = session?.user.role === "owner" || session?.user.role === "admin";

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-4 sm:p-8">
      <PageHead title={ws.title} subtitle={ws.subtitle} />

      {/* Loading */}
      {loading && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          {ws.loading}
        </div>
      )}

      {error && (
        <div className="rounded-md border border-destructive/30 bg-destructive/8 px-4 py-3 text-sm text-destructive">
          {error}
          {error === ws.errors.noWorkspace && (
            <div className="mt-2">
              <a href="/settings/workspace/create" className="text-primary underline">
                {ws.createWorkspace}
              </a>
            </div>
          )}
        </div>
      )}

      {/* Org info */}
      {org && (
        <div className="rounded-lg border border-border bg-card p-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10">
              <Building2 className="h-5 w-5 text-primary" aria-hidden="true" />
            </div>
            <div className="flex-1">
              <p className="font-semibold">{orgDisplayName(org.name, t.decisionGuards.untitledCompany)}</p>
              <p className="text-xs text-muted-foreground">/{org.slug}</p>
              <div className="mt-2 flex flex-wrap gap-3 text-xs text-muted-foreground">
                <span className="rounded bg-muted px-2 py-0.5">{planName ? ws.planBadge.replace("{plan}", planName) : ws.planUnknown}</span>
                <span>{ws.memberCount.replace("{count}", String(org.member_count)).replace("{max}", String(org.max_members))}</span>
                {org.locale && (
                  // i18n-exempt: backend data values (org locale tag + ISO currency code)
                  <span className="rounded bg-muted px-2 py-0.5">{org.base_currency_confirmed === false ? org.locale : `${org.locale} · ${org.base_currency}`}</span>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {org && loaded && !error && isAdmin && org.base_currency_confirmed === false && (
        <BaseCurrencyCard
          orgId={org.org_id}
          onConfirmed={(code) => setOrg({ ...org, base_currency: code, base_currency_confirmed: true })}
        />
      )}
      {org && loaded && !error && isAdmin && <SizeProfileCard />}
      {org && loaded && !error && isAdmin && <MaterialityCard />}
      {org && loaded && !error && isAdmin && <IpAllowListCard />}
      {org && loaded && !error && isAdmin && !pilotMode && <BriefingRecipientsCard />}

      {org && loaded && !error && (
        <LocaleSettingsPanel
          org={org}
          isAdmin={isAdmin}
          headers={headers}
          onUpdated={setOrg}
        />
      )}

      {org && loaded && !error && (
        // Rarely needed, and technical: kept out of the way until asked for.
        <details className="space-y-3">
          <summary className="cursor-pointer text-sm underline underline-offset-4">{ws.advanced}</summary>
          <SemanticModelPanel isAdmin={isAdmin} />
        </details>
      )}

      {loaded && !error && !pilotMode && <AlertPreferencesPanel />}
      {loaded && !error && isAdmin && !pilotMode && <DeliveryStatusCard />}
      {loaded && !error && isAdmin && (
        <Link href="/bekleyen-kayitlar#hatirlanan-cevaplar" className="block text-sm underline underline-offset-4">
          {t.heldRows.mappingsLink}
        </Link>
      )}

      {/* Members */}
      {loaded && !error && (
        <div className="rounded-lg border border-border bg-card">
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <h2 className="flex items-center gap-2 tc-display text-[22px] leading-tight">
              <Users className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
              {ws.members.title.replace("{count}", String(members.length))}
            </h2>
          </div>
          <div className="divide-y divide-border/50">
            {members.map((m) => (
              <div key={m.user_id} className="flex items-center gap-3 px-4 py-3">
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold">
                  {(m.full_name ?? m.email).slice(0, 2).toUpperCase()}
                </div>
                <div className="flex-1 min-w-0">
                  <p className="truncate text-sm font-medium">{m.full_name ?? m.email}</p>
                  <p className="truncate text-xs text-muted-foreground">{m.email}</p>
                </div>
                <RoleBadge role={m.role} />
                {isAdmin && m.user_id !== session?.user.id && m.role !== "owner" && (
                  <button
                    onClick={() => removeMember(m.user_id)}
                    className="rounded p-1 text-muted-foreground transition-colors hover:text-destructive"
                    aria-label={ws.members.removeAria.replace("{email}", m.email)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            ))}
            {!members.length && (
              <p className="px-4 py-3 text-sm text-muted-foreground">{ws.members.empty}</p>
            )}
          </div>
        </div>
      )}

      {isAdmin && loaded && !error && (
        <AccountantInviteCard members={members} currentUserId={session?.user.id} onChanged={() => void loadData()} />
      )}

      {/* Invite */}
      {isAdmin && loaded && !error && (
        <div className="rounded-lg border border-border bg-card p-4">
          <h2 className="mb-3 flex items-center gap-2 tc-display text-[22px] leading-tight">
            <UserPlus className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            {ws.invite.title}
          </h2>

          {inviteError && (
            <p className="mb-3 rounded border border-destructive/30 bg-destructive/8 px-3 py-2 text-xs text-destructive">
              {inviteError}
            </p>
          )}

          <form onSubmit={handleInvite} className="flex gap-2">
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder={ws.invite.placeholder}
              className={cn(
                "h-8 flex-1 rounded-md border border-border bg-background px-3 text-sm",
                "placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              )}
            />
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value)}
              aria-label={ws.invite.roleLabel}
              className="h-8 rounded-md border border-border bg-background px-2 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {grantable.map((r) => (
                <option key={r} value={r}>{roleLabel(r, ws.roles)}</option>
              ))}
            </select>
            <button
              type="submit"
              disabled={inviting || !inviteEmail}
              className={cn(
                "flex h-8 items-center gap-1.5 rounded-md bg-primary px-3 text-xs font-medium text-primary-foreground",
                "transition-opacity hover:opacity-90 disabled:pointer-events-none disabled:opacity-50"
              )}
            >
              {inviting ? <Loader2 className="h-3 w-3 animate-spin" /> : <Mail className="h-3 w-3" />}
              {ws.invite.button}
            </button>
          </form>

          {inviteLink && <div className="mt-2"><InviteLinkNotice url={inviteLink.url} headline={inviteLink.headline} /></div>}
          {inviteNotice && (
            <p role="status" className="mt-2 text-xs text-foreground">{inviteNotice}</p>
          )}

          <p className="mt-2 text-xs text-muted-foreground">
            {ws.invite.hint}
          </p>

          <dl className="mt-3 space-y-1.5 text-xs">
            {grantable.map((r) => (
              <div key={r} className={cn("flex gap-2", r === inviteRole ? "text-foreground" : "text-muted-foreground")}>
                <dt className="w-24 shrink-0 font-medium">{roleLabel(r, ws.roles)}</dt>
                <dd className="m-0">{ws.roleDescriptions[r as keyof typeof ws.roleDescriptions]}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      {/* Pending invites */}
      {isAdmin && invites.length > 0 && (
        <div className="rounded-lg border border-border bg-card">
          <div className="border-b border-border px-4 py-3">
            <h2 className="tc-display text-[22px] leading-tight">{ws.pendingInvites.title.replace("{count}", String(invites.length))}</h2>
          </div>
          <div className="divide-y divide-border/50">
            {invites.map((inv) => (
              <div key={inv.invite_id} className="flex items-center gap-3 px-4 py-3">
                <Mail className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                <div className="flex-1 min-w-0">
                  <p className="truncate text-sm">{inv.email}</p>
                  <p className="text-xs text-muted-foreground">
                    {ws.pendingInvites.expiresAt
                      .replace("{role}", roleLabel(inv.role, ws.roles))
                      .replace("{date}", new Date(inv.expires_at).toLocaleDateString(dateTag))}
                  </p>
                </div>
                <button
                  onClick={() => cancelInvite(inv.invite_id)}
                  className="rounded p-1 text-muted-foreground transition-colors hover:text-destructive"
                  aria-label={ws.pendingInvites.cancelAria}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
