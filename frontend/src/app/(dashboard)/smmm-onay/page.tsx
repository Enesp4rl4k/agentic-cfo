"use client";

export const dynamic = "force-dynamic";

import { useState, useEffect, useCallback } from "react";
import {
  CheckCircle2, XCircle, Edit3, RefreshCw, ChevronDown, ChevronUp,
  AlertTriangle, Clock, FileText, TrendingUp, Users, Filter,
} from "lucide-react";
import { apiClient } from "@/lib/api/client";
import { cn } from "@/lib/utils";
import { PageHead } from "@/components/brand-app/PageHead";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { GuvenRozeti, type Guven } from "@/components/smmm/GuvenRozeti";
import { OgrenilmisKurallar } from "@/components/smmm/OgrenilmisKurallar";
import { DonemKilitleri } from "@/components/smmm/DonemKilitleri";
import { MusavirPaketi } from "@/components/smmm/MusavirPaketi";
import { useI18n } from "@/hooks/useI18n";
import { BeyondViewerOnly } from "@/components/ui/beyond-viewer-only";
import { NoPermissionNotice } from "@/components/ui/no-permission-notice";
import { isForbidden } from "@/lib/forbidden";
import { useCurrencyFormat } from "@/hooks/useCurrencyFormat";

// ── Types ──────────────────────────────────────────────────────────────────────

interface OnayKaydi {
  id:                      string;
  job_id:                  string;
  kayit_id:                string;
  durum:                   "bekliyor" | "onaylandi" | "duzeltildi" | "reddedildi";
  tx_description:          string | null;
  /** Kuruş, like every amount. */
  tx_amount_kurus:         number | null;
  tx_tarih:                string | null;
  otomatik_hesap_kodu:     string | null;
  otomatik_confidence:     number | null;
  otomatik_yontem:         string | null;
  onay_neden:              string | null;
  /** Whether the signed-in role may decide this entry (null: not told). */
  karar_verebilir?:        boolean | null;
  /** Why not, in the server's words. */
  karar_engeli?:           string | null;
  /** Evidence level, what matched, measured accuracy. Null for older entries. */
  guven?:                  Guven | null;
  duzeltilmis_hesap_kodu:  string | null;
  duzeltilmis_hesap_adi:   string | null;
  onaylayan_user_id:       string | null;
  onay_zamani:             string | null;
  onay_notu:               string | null;
  orijinal_kayit:          Record<string, unknown> | null;
  created_at:              string;
}

interface OnayStats {
  bekliyor:    number;
  onaylandi:   number;
  duzeltildi:  number;
  reddedildi:  number;
  toplam:      number;
  avg_confidence: number | null;
  onay_orani:  number;
}

/** Filter chips, in the order the queue has always shown them. */
const FILTER_ORDER = ["bekliyor", "onaylandi", "duzeltildi", "reddedildi", "all"] as const;

// ── Helpers ───────────────────────────────────────────────────────────────────

/** Colour is presentation; the status word comes from `t.smmmOnay.status`. */
function DurumBadge({ durum, status }: { durum: string; status: Record<string, string> }) {
  const colors: Record<string, string> = {
    bekliyor:   "bg-yellow-500/10 text-yellow-400 border-yellow-500/20",
    onaylandi:  "bg-emerald-500/10 text-emerald-400 border-emerald-500/20",
    duzeltildi: "bg-blue-500/10 text-blue-400 border-blue-500/20",
    reddedildi: "bg-red-500/10 text-red-400 border-red-500/20",
  };
  const color = colors[durum] ?? "bg-muted text-muted-foreground border-border";
  // Unknown `durum` keys are backend data, so they print exactly as they arrive.
  const label = status[durum] ?? durum;
  return (
    <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-semibold", color)}>
      {label}
    </span>
  );
}

/** `tx_amount_kurus` is kuruş; `fmt` takes lira. A zero is shown, not hidden. */
function fmtAmount(kurus: number | null, fmt: (value: number) => string): string {
  if (kurus === null) return "—";
  return fmt(kurus / 100);
}

function fmtDate(d: string | null, dateTag: string): string {
  if (!d) return "—";
  return new Date(d).toLocaleDateString(dateTag, { day: "2-digit", month: "short", year: "numeric" });
}

/**
 * The server's reason when a decision was refused for the role (403) — the
 * policy reserves the entry for the owner or the accountant, and "failed"
 * alone leaves a person guessing. Anything else (network, 5xx) gets the
 * page's own wording.
 */
function refusalReason(e: unknown): string | null {
  if (e instanceof Error && (e as Error & { status?: number }).status === 403 && e.message) {
    return e.message;
  }
  return null;
}

// ── Düzeltme modal ────────────────────────────────────────────────────────────

function DuzelModal({
  kayit, onClose, onSuccess,
}: { kayit: OnayKaydi; onClose: () => void; onSuccess: () => void }) {
  const { t } = useI18n();
  const d = t.smmmOnay.duzelt;
  const fmt = useCurrencyFormat();
  const [hesapKodu, setHesapKodu] = useState(kayit.otomatik_hesap_kodu ?? "");
  const [hesapAdi,  setHesapAdi]  = useState("");
  const [aciklama,  setAciklama]  = useState("");
  const [loading,   setLoading]   = useState(false);
  const [error,     setError]     = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!hesapKodu.trim()) { setError(d.codeRequired); return; }
    if (!hesapAdi.trim())  { setError(d.nameRequired); return; }
    setLoading(true); setError(null);
    try {
      await apiClient.post(`/smmm/onay/${kayit.id}/duzeltle`, {
        hesap_kodu: hesapKodu,
        hesap_adi:  hesapAdi,
        aciklama:   aciklama || null,
      });
      onSuccess();
    } catch (e) {
      setError(refusalReason(e) ?? d.saveError);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <Card className="w-full max-w-md p-5 space-y-4">
        <h3 className="font-semibold">{d.title}</h3>
        <div className="text-xs text-muted-foreground bg-muted/30 rounded p-2">
          <p className="truncate">{kayit.tx_description ?? "—"}</p>
          <p className="font-mono mt-0.5">{fmtAmount(kayit.tx_amount_kurus, fmt)}</p>
        </div>
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="space-y-1">
            <label className="text-xs text-muted-foreground">{d.codeLabel}</label>
            <input type="text" value={hesapKodu}
              onChange={(e) => setHesapKodu(e.target.value)}
              placeholder={d.codePlaceholder}
              className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring font-mono"
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs text-muted-foreground">{d.nameLabel}</label>
            <input type="text" value={hesapAdi}
              onChange={(e) => setHesapAdi(e.target.value)}
              placeholder={d.namePlaceholder}
              className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs text-muted-foreground">{d.reasonLabel}</label>
            <textarea value={aciklama} rows={2}
              onChange={(e) => setAciklama(e.target.value)}
              className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring resize-none"
            />
          </div>
          {error && <p className="text-xs text-red-400">{error}</p>}
          <div className="flex gap-2 justify-end pt-1">
            <Button type="button" variant="outline" onClick={onClose}>{t.smmmOnay.cancel}</Button>
            <Button type="submit" disabled={loading}>
              {loading ? d.saving : d.save}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}

// ── Red modal ─────────────────────────────────────────────────────────────────

function RedModal({
  kayit, onClose, onSuccess,
}: { kayit: OnayKaydi; onClose: () => void; onSuccess: () => void }) {
  const { t } = useI18n();
  const r = t.smmmOnay.red;
  const [neden,   setNeden]   = useState("");
  const [loading, setLoading] = useState(false);
  const [error,   setError]   = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!neden.trim()) { setError(r.reasonRequired); return; }
    setLoading(true); setError(null);
    try {
      await apiClient.post(`/smmm/onay/${kayit.id}/reddet`, { neden });
      onSuccess();
    } catch (e) {
      setError(refusalReason(e) ?? r.rejectError);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <Card className="w-full max-w-sm p-5 space-y-4">
        <h3 className="font-semibold text-red-400">{r.title}</h3>
        <p className="text-xs text-muted-foreground truncate">{kayit.tx_description ?? "—"}</p>
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="space-y-1">
            <label className="text-xs text-muted-foreground">{r.reasonLabel}</label>
            <textarea value={neden} rows={3}
              onChange={(e) => setNeden(e.target.value)}
              placeholder={r.reasonPlaceholder}
              className="w-full rounded border border-input bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring resize-none"
            />
          </div>
          {error && <p className="text-xs text-red-400">{error}</p>}
          <div className="flex gap-2 justify-end">
            <Button type="button" variant="outline" onClick={onClose}>{t.smmmOnay.cancel}</Button>
            <Button type="submit" variant="destructive" disabled={loading}>
              {loading ? t.smmmOnay.processing : r.submit}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}

// ── Onay card ─────────────────────────────────────────────────────────────────

function OnayCard({
  kayit, selected, onSelect, onRefresh,
}: {
  kayit:     OnayKaydi;
  selected:  boolean;
  onSelect:  (id: string, checked: boolean) => void;
  onRefresh: () => void;
}) {
  const { t, locale } = useI18n();
  const card = t.smmmOnay.card;
  const actions = t.smmmOnay.actions;
  const fmt = useCurrencyFormat();
  const dateTag = locale === "tr" ? "tr-TR" : "en-US";
  const [expanded,    setExpanded]    = useState(false);
  const [showDuzel,   setShowDuzel]   = useState(false);
  const [showReddet,  setShowReddet]  = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  async function handleOnayla() {
    setActionLoading(true);
    setActionError(null);
    try {
      await apiClient.post(`/smmm/onay/${kayit.id}/onayla`, {});
      onRefresh();
    } catch (e) {
      setActionError(refusalReason(e) ?? actions.approveError);
    } finally {
      setActionLoading(false);
    }
  }

  const isBekliyor = kayit.durum === "bekliyor";
  // The role cannot decide this one: shown, with the reason, but not offered.
  const engelli = isBekliyor && kayit.karar_verebilir === false;

  return (
    <>
      <div className={cn(
        "rounded-lg border transition-colors",
        isBekliyor ? "border-border bg-card" : "border-border/50 bg-muted/10",
        selected && "border-primary/50 bg-primary/5"
      )}>
        <div className="flex items-start gap-3 p-3">
          {/* Checkbox (only for bekliyor) */}
          {isBekliyor && (
            <input type="checkbox" checked={selected} disabled={engelli}
              onChange={(e) => onSelect(kayit.id, e.target.checked)}
              className="mt-1 h-3.5 w-3.5 rounded border-border"
              aria-label={card.selectAria.replace("{name}", kayit.tx_description ?? "")}
            />
          )}

          {/* Main content */}
          <div className="flex-1 min-w-0 space-y-1.5">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <p className="text-sm font-medium truncate">{kayit.tx_description ?? card.noDescription}</p>
              <DurumBadge durum={kayit.durum} status={t.smmmOnay.status} />
            </div>

            <div className="flex items-center gap-3 text-xs text-muted-foreground flex-wrap">
              <span className="font-mono font-semibold text-foreground">{fmtAmount(kayit.tx_amount_kurus, fmt)}</span>
              <span>{fmtDate(kayit.tx_tarih, dateTag)}</span>
              {kayit.otomatik_hesap_kodu && (
                <span className="rounded bg-muted px-1.5 py-0.5 font-mono">
                  {kayit.otomatik_hesap_kodu}
                  {kayit.duzeltilmis_hesap_kodu && kayit.duzeltilmis_hesap_kodu !== kayit.otomatik_hesap_kodu && (
                    <> → <span className="text-blue-400">{kayit.duzeltilmis_hesap_kodu}</span></>
                  )}
                </span>
              )}
            </div>

            {/* Was "%30 güven": a number with no stated meaning. */}
            <GuvenRozeti guven={kayit.guven} />

            {/* Onay neden — backend field value, not our copy. */}
            {kayit.onay_neden && (
              <p className="text-[11px] text-orange-400 border border-orange-500/20 bg-orange-500/5 rounded px-2 py-1">
                ⚠ {kayit.onay_neden}
              </p>
            )}
            {engelli && kayit.karar_engeli && (
              <p className="text-[11px] text-muted-foreground border border-border rounded px-2 py-1">
                {kayit.karar_engeli}
              </p>
            )}
            {actionError && (
              <p role="alert" className="text-[11px] text-red-400">{actionError}</p>
            )}

            {/* Expandable details */}
            {kayit.orijinal_kayit && (
              <button
                onClick={() => setExpanded((v) => !v)}
                className="flex items-center gap-1 text-[11px] text-muted-foreground hover:text-foreground"
              >
                {expanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                {expanded ? card.hideDetails : card.showOriginal}
              </button>
            )}
            {expanded && kayit.orijinal_kayit && (
              <pre className="rounded bg-muted/30 p-2 text-[10px] font-mono overflow-x-auto max-h-32">
                {JSON.stringify(kayit.orijinal_kayit, null, 2)}
              </pre>
            )}
          </div>

          {/* Action buttons (only for bekliyor) */}
          {isBekliyor && (
            <div className="flex items-center gap-1 shrink-0">
              <button
                onClick={handleOnayla}
                disabled={actionLoading || engelli}
                className="rounded p-1.5 text-emerald-400 hover:bg-emerald-500/10 transition-colors disabled:opacity-50"
                title={actions.approve}
                aria-label={actions.approve}
              >
                <CheckCircle2 className="h-4 w-4" />
              </button>
              <button
                onClick={() => setShowDuzel(true)}
                disabled={actionLoading || engelli}
                className="rounded p-1.5 text-blue-400 hover:bg-blue-500/10 transition-colors disabled:opacity-50"
                title={actions.correct}
                aria-label={actions.correct}
              >
                <Edit3 className="h-4 w-4" />
              </button>
              <button
                onClick={() => setShowReddet(true)}
                disabled={actionLoading || engelli}
                className="rounded p-1.5 text-red-400 hover:bg-red-500/10 transition-colors disabled:opacity-50"
                title={actions.reject}
                aria-label={actions.reject}
              >
                <XCircle className="h-4 w-4" />
              </button>
            </div>
          )}
        </div>
      </div>

      {showDuzel && (
        <DuzelModal kayit={kayit} onClose={() => setShowDuzel(false)} onSuccess={() => { setShowDuzel(false); onRefresh(); }} />
      )}
      {showReddet && (
        <RedModal kayit={kayit} onClose={() => setShowReddet(false)} onSuccess={() => { setShowReddet(false); onRefresh(); }} />
      )}
    </>
  );
}

// ── Main page ──────────────────────────────────────────────────────────────────

/** A read-only member may not use the accountant's approval queue: the screen says so and asks for nothing. */
export default function SMMMonayPage() {
  return <BeyondViewerOnly><SMMMonay /></BeyondViewerOnly>;
}

function SMMMonay() {
  const { t } = useI18n();
  const st = t.smmmOnay;
  const [kayitlar,  setKayitlar]  = useState<OnayKaydi[]>([]);
  const [stats,     setStats]     = useState<OnayStats | null>(null);
  const [loading,   setLoading]   = useState(false);
  const [durum,     setDurum]     = useState<string>("bekliyor");
  const [selected,  setSelected]  = useState<Set<string>>(new Set());
  const [bulkLoading, setBulkLoading] = useState(false);
  const [error,     setError]     = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const [qRes, sRes] = await Promise.all([
        apiClient.get<{ data: { kayitlar: OnayKaydi[] } }>(`/smmm/onay/queue?durum=${durum}&limit=100`),
        apiClient.get<{ data: OnayStats }>("/smmm/onay/stats"),
      ]);
      setKayitlar(qRes.data.data.kayitlar ?? []);
      setStats(sRes.data.data);
      setSelected(new Set());
      setForbidden(false);
    } catch (e) {
      if (isForbidden(e)) setForbidden(true);
      else setError(st.loadError);
    } finally {
      setLoading(false);
    }
  }, [durum, st]);

  useEffect(() => { fetchData(); }, [fetchData]);

  function handleSelect(id: string, checked: boolean) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (checked) next.add(id); else next.delete(id);
      return next;
    });
  }

  function handleSelectAll(checked: boolean) {
    if (checked) {
      setSelected(
        new Set(
          kayitlar
            .filter((k) => k.durum === "bekliyor" && k.karar_verebilir !== false)
            .map((k) => k.id),
        ),
      );
    } else {
      setSelected(new Set());
    }
  }

  async function handleBulkApprove() {
    if (selected.size === 0) return;
    if (!confirm(st.bulk.confirm.replace("{count}", String(selected.size)))) return;
    setBulkLoading(true);
    try {
      await apiClient.post("/smmm/onay/toplu-onayla", { kayit_idler: Array.from(selected) });
      fetchData();
    } catch (e) {
      setError(refusalReason(e) ?? st.bulk.error);
    } finally {
      setBulkLoading(false);
    }
  }

  const bekleyenSayisi = stats?.bekliyor ?? 0;
  const allBekliyor = kayitlar.filter((k) => k.durum === "bekliyor");

  // A role the server refuses (a viewer) is told so; "the queue is empty" would claim the entries do not exist.
  if (forbidden) return <NoPermissionNotice className="p-6" />;

  return (
    <main className="mx-auto max-w-screen-xl space-y-6 p-4 sm:p-6 lg:p-8">
      {/* Header */}
      <PageHead
        title={st.title}
        subtitle={st.subtitle}
        aside={
          <div className="flex items-center gap-3">
            {bekleyenSayisi > 0 && (
              <span className="rounded-full border border-orange-500/30 bg-orange-500/15 px-2.5 py-0.5 text-sm font-bold text-orange-400">
                {st.pendingBadge.replace("{count}", String(bekleyenSayisi))}
              </span>
            )}
            <Button variant="outline" size="sm" className="min-h-[44px] min-w-[44px]" onClick={fetchData} disabled={loading} aria-label={st.refresh}>
              <RefreshCw className={cn("h-4 w-4", loading && "animate-spin")} />
            </Button>
          </div>
        }
      />

      {/* Stats row */}
      {stats && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            { label: st.status.bekliyor,   value: stats.bekliyor,   color: "text-yellow-400" },
            { label: st.status.onaylandi,  value: stats.onaylandi,  color: "text-emerald-400" },
            { label: st.status.duzeltildi, value: stats.duzeltildi, color: "text-blue-400" },
            { label: st.status.reddedildi, value: stats.reddedildi, color: "text-red-400" },
          ].map((s) => (
            <Card key={s.label} className="p-3 space-y-0.5">
              <p className="text-xs text-muted-foreground">{s.label}</p>
              <p className={cn("text-2xl font-bold tabular-nums", s.color)}>{s.value}</p>
            </Card>
          ))}
        </div>
      )}

      {/* Filter + Bulk actions */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          <Filter className="h-4 w-4 text-muted-foreground" />
          {FILTER_ORDER.map((d) => (
            <button
              key={d}
              onClick={() => setDurum(d)}
              className={cn(
                "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                durum === d
                  ? "border-primary/50 bg-primary/10 text-primary"
                  : "border-border text-muted-foreground hover:text-foreground"
              )}
            >
              {st.filters[d]}
            </button>
          ))}
        </div>

        {durum === "bekliyor" && allBekliyor.length > 0 && (
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1.5 text-xs text-muted-foreground cursor-pointer">
              <input type="checkbox"
                checked={selected.size === allBekliyor.length && allBekliyor.length > 0}
                onChange={(e) => handleSelectAll(e.target.checked)}
                className="h-3.5 w-3.5"
              />
              {st.bulk.selectAll.replace("{count}", String(allBekliyor.length))}
            </label>
            {selected.size > 0 && (
              <Button size="sm" onClick={handleBulkApprove} disabled={bulkLoading}>
                <CheckCircle2 className="h-3.5 w-3.5 mr-1.5" />
                {bulkLoading
                  ? st.processing
                  : st.bulk.approve.replace("{count}", String(selected.size))}
              </Button>
            )}
          </div>
        )}
      </div>

      {/* Error */}
      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">{error}</div>
      )}

      {/* Queue */}
      {loading && kayitlar.length === 0 ? (
        <div className="space-y-2">
          {[1, 2, 3].map((i) => (
            <div key={i} className="rounded-lg border border-border bg-card p-3 animate-pulse space-y-2">
              <div className="h-4 w-64 rounded bg-muted" />
              <div className="h-3 w-32 rounded bg-muted" />
            </div>
          ))}
        </div>
      ) : kayitlar.length === 0 ? (
        <Card className="p-12 text-center space-y-3">
          <CheckCircle2 className="h-10 w-10 text-emerald-400 mx-auto" />
          <p className="font-semibold text-emerald-400">
            {durum === "bekliyor" ? st.empty.allApproved : st.empty.noRecords}
          </p>
          <p className="text-sm text-muted-foreground">
            {durum === "bekliyor"
              ? st.empty.allApprovedBody
              : st.empty.noRecordsBody}
          </p>
        </Card>
      ) : (
        <div className="space-y-2">
          {kayitlar.map((kayit) => (
            <OnayCard
              key={kayit.id}
              kayit={kayit}
              selected={selected.has(kayit.id)}
              onSelect={handleSelect}
              onRefresh={fetchData}
            />
          ))}
        </div>
      )}

      <DonemKilitleri />

      <MusavirPaketi />

      <OgrenilmisKurallar />
    </main>
  );
}
