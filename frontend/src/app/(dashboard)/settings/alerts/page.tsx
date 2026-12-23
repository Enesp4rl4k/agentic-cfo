"use client";

import { useEffect, useState } from "react";
import { apiClient } from "@/lib/api/client";
import { useI18n } from "@/hooks/useI18n";
import { DeliveryStatusCard } from "@/components/org/DeliveryStatusCard";

/** The page's form: the server stores recipients as a list and "enabled" as `outbound_enabled`. */
type Prefs = {
  slack_webhook_url?: string;
  email_recipients?: string;
  enabled?: boolean;
};

type StoredPrefs = {
  slack_webhook_url?: string | null;
  email_recipients?: string[];
  outbound_enabled?: boolean;
  channels?: string[];
};

const PREFS_PATH = "/notifications/preferences";

function toForm(stored: StoredPrefs): Prefs {
  return {
    slack_webhook_url: stored.slack_webhook_url ?? "",
    email_recipients: (stored.email_recipients ?? []).join(", "),
    enabled: stored.outbound_enabled ?? true,
  };
}

function toStored(prefs: Prefs): StoredPrefs {
  const recipients = (prefs.email_recipients ?? "")
    .split(/[,;\s]+/)
    .map((x) => x.trim())
    .filter(Boolean);
  const slack = (prefs.slack_webhook_url ?? "").trim();
  return {
    slack_webhook_url: slack,
    email_recipients: recipients,
    outbound_enabled: Boolean(prefs.enabled),
    channels: ["dashboard", ...(recipients.length ? ["email"] : []), ...(slack ? ["slack"] : [])],
  };
}

export default function AlertsSettingsPage() {
  const { t } = useI18n();
  const a = t.settingsAlerts;
  const [prefs, setPrefs] = useState<Prefs>({ enabled: true });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const res = await apiClient.get<{ data: StoredPrefs }>(PREFS_PATH);
        if (!cancelled && res.data?.data) setPrefs(toForm(res.data.data));
      } catch {
        // The form stays on its defaults; saving still says plainly if it fails.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function save() {
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      await apiClient.put(PREFS_PATH, toStored(prefs));
      setMessage(a.saved);
    } catch (e) {
      // Never "saved" when it was not: a copy kept in the browser is not a delivery setting.
      setError(e instanceof Error && e.message ? e.message : a.saveFailed);
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="mx-auto max-w-xl space-y-6 p-4 sm:p-6 lg:p-8">
      <div>
        <h1 className="text-2xl font-bold">{a.title}</h1>
        <p className="text-sm text-muted-foreground">
          {a.subtitle}
        </p>
      </div>

      <div className="space-y-1">
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={Boolean(prefs.enabled)}
            aria-describedby="outbound-hint"
            onChange={(e) => setPrefs((p) => ({ ...p, enabled: e.target.checked }))}
          />
          {a.enable}
        </label>
        <p id="outbound-hint" className="text-xs text-muted-foreground">{a.enableHint}</p>
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium" htmlFor="slack">{a.slackLabel}</label>
        <input
          id="slack"
          className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
          value={prefs.slack_webhook_url ?? ""}
          onChange={(e) => setPrefs((p) => ({ ...p, slack_webhook_url: e.target.value }))}
          placeholder={a.slackPlaceholder}
        />
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium" htmlFor="email">{a.emailLabel}</label>
        <input
          id="email"
          className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
          value={prefs.email_recipients ?? ""}
          onChange={(e) => setPrefs((p) => ({ ...p, email_recipients: e.target.value }))}
          placeholder={a.emailPlaceholder}
        />
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}
      {message && <p className="text-sm text-emerald-600">{message}</p>}

      <button
        type="button"
        disabled={saving}
        onClick={() => void save()}
        className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-50"
      >
        {saving ? a.saving : a.save}
      </button>

      <DeliveryStatusCard />
    </main>
  );
}
