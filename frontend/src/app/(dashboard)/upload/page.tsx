"use client";

import {
  UPLOAD_ACCEPT, UPLOAD_FORMATS_TEXT, UPLOAD_FORMATS_WORDS, UPLOAD_MAX_MB, isAboutTheFile, isAcceptedUploadName,
} from "@/lib/upload-formats";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Upload, AlertTriangle, CheckCircle2, XCircle,
  RefreshCw, ArrowRight, ChevronDown, ChevronUp, Info, Files, Building2,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useI18n } from "@/hooks/useI18n";
import { useCan } from "@/hooks/useCan";
import {
  validateAndUpload, acceptColumnMapping,
  type ValidationResult, type ColumnInfo,
} from "@/lib/api/data_quality";
import { UploadAllowanceNote, useUploadAllowance } from "@/components/upload/UploadAllowance";
import { MultiBatchUpload } from "@/components/upload/MultiBatchUpload";
import { QuickDemoBanner } from "@/components/demo/QuickDemoBanner";
import { LedgerUpdateNotice } from "@/components/ledger/LedgerUpdateNotice";
import { useRefreshWhenLedgerDone } from "@/hooks/useLedgerRefresh";
import { POST_UPLOAD_ROUTE } from "@/lib/routes";
import { useQuery } from "@tanstack/react-query";
import { IngestCounts } from "@/components/held-rows/IngestCounts";
import { getJobStatus } from "@/lib/api/cfo";
import { apiClient } from "@/lib/api/client";

// ── Health score helpers ──────────────────────────────────────────────────────

/** The server detects the encoding; UTF-8 (with or without a byte-order mark) is the one that reads every Turkish letter safely. */
function isUtf8(encoding: string): boolean {
  return /^utf-?8(-sig)?$/i.test(encoding);
}

function healthColor(score: number): string {
  if (score >= 90) return "text-emerald-400";
  if (score >= 75) return "text-emerald-400";
  if (score >= 55) return "text-amber-400";
  if (score >= 35) return "text-orange-400";
  return "text-red-400";
}

function healthBg(score: number): string {
  if (score >= 90) return "bg-emerald-500/15";
  if (score >= 75) return "bg-emerald-500/10";
  if (score >= 55) return "bg-amber-500/10";
  if (score >= 35) return "bg-orange-500/10";
  return "bg-red-500/10";
}

function healthBorder(score: number): string {
  if (score >= 75) return "border-emerald-500/30";
  if (score >= 55) return "border-amber-500/30";
  if (score >= 35) return "border-orange-500/30";
  return "border-red-500/30";
}

function healthLabel(label: string, labels: Record<string, string>): string {
  return labels[label] ?? label;
}

// ── Health Score Ring ─────────────────────────────────────────────────────────

function HealthScoreRing({ score, label }: { score: number; label: string }) {
  const { t } = useI18n();
  const radius = 36;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (score / 100) * circumference;

  return (
    <div className="flex flex-col items-center gap-1">
      <svg width="96" height="96" viewBox="0 0 96 96" aria-hidden="true">
        <circle cx="48" cy="48" r={radius} fill="none" strokeWidth="8" className="stroke-border" />
        <circle
          cx="48" cy="48" r={radius} fill="none" strokeWidth="8"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          transform="rotate(-90 48 48)"
          className={cn(
            "transition-all duration-700",
            score >= 75 ? "stroke-emerald-400" :
            score >= 55 ? "stroke-amber-400" :
            score >= 35 ? "stroke-orange-400" : "stroke-red-400"
          )}
        />
        <text x="48" y="44" textAnchor="middle" className="fill-foreground text-xl font-bold" fontSize="20">
          {score}
        </text>
        <text x="48" y="60" textAnchor="middle" className="fill-muted-foreground" fontSize="10">
          /100
        </text>
      </svg>
      <span className={cn("text-sm font-semibold", healthColor(score))}>
        {healthLabel(label, t.upload.health)}
      </span>
    </div>
  );
}

// ── Column mapping row ────────────────────────────────────────────────────────

function systemFields(fields: Record<string, string>): Array<{ value: string; label: string }> {
  return [
    { value: "",             label: fields.none },
    { value: "date",         label: fields.date },
    { value: "amount",       label: fields.amount },
    { value: "description",  label: fields.description },
    { value: "category",     label: fields.category },
    { value: "reference",    label: fields.reference },
  ];
}

function ColumnMappingRow({
  col,
  mappedField,
  onChange,
}: {
  col: ColumnInfo;
  mappedField: string;
  onChange: (field: string) => void;
}) {
  const { t } = useI18n();
  const { mapping } = t.upload;

  const typeIcon =
    col.detected_type === "date" ? "📅" :
    col.detected_type === "amount" ? "💰" :
    col.detected_type === "text" ? "📝" : "🔢";

  return (
    <div className="flex items-center gap-3 rounded-lg border border-border bg-card px-3 py-2.5">
      {/* Column name */}
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <span aria-hidden="true">{typeIcon}</span>
          <span className="truncate text-sm font-medium">{col.raw_name}</span>
          {col.issues.length > 0 && (
            <span title={col.issues.join("; ")}>
              <AlertTriangle className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
            </span>
          )}
        </div>
        <p className="mt-0.5 text-[11px] text-muted-foreground">
          {col.null_pct > 0 &&
            mapping.nullShare.replace("{pct}", col.null_pct.toFixed(0))}
          {col.sample_values.slice(0, 2).join(", ")}
          {col.sample_values.length > 2 && "…"}
        </p>
      </div>

      {/* Arrow */}
      <ArrowRight className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />

      {/* System field select */}
      <select
        value={mappedField}
        onChange={(e) => onChange(e.target.value)}
        className={cn(
          "h-8 rounded-md border text-sm",
          "bg-muted/30 px-2 pr-7",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          mappedField ? "border-primary/30 text-foreground" : "border-border text-muted-foreground"
        )}
      >
        {systemFields(mapping.fields).map((f) => (
          <option key={f.value} value={f.value}>{f.label}</option>
        ))}
      </select>
    </div>
  );
}

// ── Issue list ────────────────────────────────────────────────────────────────

function IssueList({ validation }: { validation: ValidationResult }) {
  const [expanded, setExpanded] = useState(false);
  const { t } = useI18n();
  const { issues } = t.upload;

  const errors = validation.row_issues.filter((i) => i.severity === "error");
  const warnings = validation.row_issues.filter((i) => i.severity === "warning");
  const infos = validation.row_issues.filter((i) => i.severity === "info");

  const visible = expanded ? validation.row_issues : validation.row_issues.slice(0, 5);

  if (validation.row_issues.length === 0) return null;

  return (
    <div className="space-y-1.5">
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        {errors.length > 0 && (
          <span className="flex items-center gap-1 text-red-400">
            <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
            {errors.length} {issues.errors}
          </span>
        )}
        {warnings.length > 0 && (
          <span className="flex items-center gap-1 text-amber-400">
            <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
            {warnings.length} {issues.warnings}
          </span>
        )}
        {infos.length > 0 && (
          <span className="flex items-center gap-1 text-blue-400">
            <Info className="h-3.5 w-3.5" aria-hidden="true" />
            {infos.length} {issues.infos}
          </span>
        )}
      </div>

      <div className="space-y-1">
        {visible.map((issue, i) => (
          <div
            key={i}
            className={cn(
              "flex items-start gap-2 rounded-md px-3 py-2 text-xs",
              issue.severity === "error" ? "bg-red-500/8 text-red-300" :
              issue.severity === "warning" ? "bg-amber-500/8 text-amber-300" :
              "bg-blue-500/8 text-blue-300"
            )}
          >
            <span className="shrink-0 font-mono text-[10px] text-muted-foreground">
              {issue.row > 0 ? `R${issue.row}` : "—"}
            </span>
            <span className="leading-relaxed">{issue.message}</span>
          </div>
        ))}
      </div>

      {validation.row_issues.length > 5 && (
        <button
          onClick={() => setExpanded((v) => !v)}
          className="flex items-center gap-1 text-xs text-primary hover:opacity-80"
        >
          {expanded ? (
            <><ChevronUp className="h-3.5 w-3.5" aria-hidden="true" /> {issues.showLess}</>
          ) : (
            <><ChevronDown className="h-3.5 w-3.5" aria-hidden="true" /> {validation.row_issues.length - 5} {issues.showMore}</>
          )}
        </button>
      )}
    </div>
  );
}

// ── Upload drop zone ──────────────────────────────────────────────────────────

function DropZone({
  onFile,
  loading,
}: {
  onFile: (file: File) => void;
  loading: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const { t } = useI18n();
  const { dropzone } = t.upload;
  const can = useCan("upload");
  // The name of a file that was turned away for its type: said on screen, never a silent nothing.
  const [rejected, setRejected] = useState<string | null>(null);

  function accept(file: File | undefined) {
    if (!file || !can.allowed) return;
    if (!isAcceptedUploadName(file.name)) {
      setRejected(file.name);
      return;
    }
    setRejected(null);
    onFile(file);
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragging(false);
    accept(e.dataTransfer.files[0]);
  }

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label={dropzone.aria}
      aria-disabled={can.allowed ? undefined : true}
      title={can.reason ?? undefined}
      onClick={() => can.allowed && inputRef.current?.click()}
      onKeyDown={(e) => e.key === "Enter" && can.allowed && inputRef.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
      className={cn(
        "flex flex-col items-center justify-center gap-4 rounded-2xl border-2 border-dashed p-12 transition-colors cursor-pointer",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        dragging ? "border-primary bg-primary/5" : "border-border hover:border-primary/40 hover:bg-muted/30",
        loading && "pointer-events-none opacity-60",
        !can.allowed && "cursor-not-allowed opacity-60"
      )}
    >
      <div className={cn(
        "flex h-14 w-14 items-center justify-center rounded-2xl transition-colors",
        dragging ? "bg-primary/20" : "bg-muted"
      )}>
        {loading
          ? <RefreshCw className="h-6 w-6 animate-spin text-primary" aria-hidden="true" />
          : <Upload className="h-6 w-6 text-muted-foreground" aria-hidden="true" />
        }
      </div>

      <div className="text-center">
        <p className="font-semibold">
          {loading ? dropzone.analyzing : dropzone.hint}
        </p>
        <p className="mt-1 text-sm text-muted-foreground">
          {dropzone.sources}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          {dropzone.limits.replace("{size}", String(UPLOAD_MAX_MB)).replace("{formats}", UPLOAD_FORMATS_TEXT)}
        </p>
        {!can.allowed && <p className="mt-2 text-xs font-medium">{can.reason}</p>}
        {rejected && (
          <p role="alert" className="mt-3 text-sm font-medium text-destructive">
            {dropzone.unsupported.replace("{name}", rejected).replace("{formats}", UPLOAD_FORMATS_TEXT)}
          </p>
        )}
      </div>

      <input
        ref={inputRef}
        type="file"
        accept={UPLOAD_ACCEPT}
        className="sr-only"
        disabled={!can.allowed}
        onChange={(e) => {
          accept(e.target.files?.[0]);
          e.target.value = ""; // the same file chosen again must fire again
        }}
      />
    </div>
  );
}

// Where a finished upload goes. This used to be "/", which was the dashboard
// until a marketing landing page took that route — after which someone who had
// just uploaded their financials was sent to a page inviting them to sign up,
// with their job id sitting unread in the query string. /pnl is the route the
// nav labels "Dashboard" and one of the pages that actually reads ?job=.

// ── Main upload page ──────────────────────────────────────────────────────────

type Phase = "idle" | "validating" | "review" | "uploading" | "done" | "error";

/** The sentence for a failed upload: the server's own Turkish text, or ours when all that came back is a transport message. */
function uploadErrorText(e: unknown, fallback: string, serverError: string): string {
  if (!(e instanceof Error) || !e.message.trim()) return fallback;
  return /status code|network error|timeout|<html/i.test(e.message) ? serverError : e.message;
}

/**
 * One door for documents: "Verilerimi bağla" (/baglan). Plain /upload leads there. This page stays only for the
 * accountant's flow (`/upload?client=…`), where the file has to carry the client it is for.
 */
export default function UploadPage() {
  const router = useRouter();
  const hasClient = Boolean(useSearchParams().get("client"));
  useEffect(() => {
    if (!hasClient) router.replace("/baglan");
  }, [hasClient, router]);
  if (!hasClient) return null;
  return <UploadForClient />;
}

function UploadForClient() {
  const router = useRouter();
  const { t } = useI18n();
  const up = t.upload;
  // Set when an accountant arrives from the client list ("/upload?client=…").
  // Every upload path has to carry it or the file lands unattributed and the
  // portal cannot say whose work is waiting.
  const clientId = useSearchParams().get("client");
  const [clientName, setClientName] = useState<string | null>(null);

  useEffect(() => {
    if (!clientId) return;
    let live = true;
    apiClient
      .get<{ clients: Array<{ id: string; firma_adi: string }> }>("/smmm/clients")
      .then((res) => {
        const match = res.data.clients?.find((c) => c.id === clientId);
        if (live) setClientName(match?.firma_adi ?? null);
      })
      .catch(() => {
        /* The banner falls back to "seçili müşteri"; the upload still carries
           the id, which is what actually matters. */
      });
    return () => { live = false; };
  }, [clientId]);

  const [phase, setPhase] = useState<Phase>("idle");
  const [validation, setValidation] = useState<ValidationResult | null>(null);
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  // False when the refusal has nothing to do with the file (quota used up): the panel then shows the reason alone.
  const [errorAboutFile, setErrorAboutFile] = useState(true);

  // Where every row of the upload went, as soon as the run has read it (polled while this screen shows).
  const ingestCounts = useQuery({
    queryKey: ["job-ingest", jobId],
    queryFn: () => getJobStatus(jobId as string),
    enabled: phase === "done" && Boolean(jobId),
    // Polled until the rows were read and, after "completed", until the ledger holds them (`ledger_pending`).
    refetchInterval: (q) => (q.state.data?.ingest && q.state.data?.ledger_pending !== true ? false : 2000),
  });

  useRefreshWhenLedgerDone(ingestCounts.data?.ledger_pending === true);

  // Auto-redirect to dashboard once job is ready
  useEffect(() => {
    if (phase === "done" && jobId) {
      // Mark tour as pending so dashboard auto-starts the tour on first upload
      void import("@/components/ui/product-tour").then(({ markTourPending }) => {
        markTourPending();
      });

      // Small delay so the user sees the success state briefly
      const t = setTimeout(() => {
        router.push(`${POST_UPLOAD_ROUTE}?job=${jobId}`);
      }, 1200);
      return () => clearTimeout(t);
    }
  }, [phase, jobId, router]);

  // Process file: validate + optionally start analysis
  const handleFile = useCallback(async (file: File) => {
    setSelectedFile(file);
    setPhase("validating");
    setErrorMsg(null);
    setValidation(null);

    try {
      const result = await validateAndUpload(file, { minScore: 40, clientId });

      if (result.validation) {
        setValidation(result.validation);
        // Initialize mapping from auto-detected
        setColumnMapping(result.validation.column_mapping);
      }

      if (result.started && result.job_id) {
        // High-quality file — auto-started
        setJobId(result.job_id);
        setPhase("done");
      } else if (result.job_id) {
        // Stored, but the analysis did not start (queue down, auto-start off): say why, not "review".
        setErrorMsg(result.blocked_reason ?? up.error.uploadFailed);
        setErrorAboutFile(false);
        setPhase("error");
      } else {
        // Needs review (low score or mapping issues)
        setPhase("review");
      }
    } catch (e) {
      setErrorMsg(uploadErrorText(e, up.error.processFailed, up.error.serverError));
      setErrorAboutFile(isAboutTheFile(e));
      setPhase("error");
    }
    // `clientId` is read inside: without it here, an accountant who switched
    // clients would keep uploading against the previous one. `up.error` holds
    // the locale's fallback copy, so a locale switch cannot leave it stale.
  }, [clientId, up.error]);

  // Force upload despite low score
  async function handleForceUpload() {
    if (!selectedFile) return;
    setPhase("uploading");
    try {
      const result = await validateAndUpload(selectedFile, { force: true, clientId });
      if (result.job_id && result.started) {
        setJobId(result.job_id);
        setPhase("done");
      } else {
        throw new Error(result.blocked_reason ?? up.error.uploadFailed);
      }
    } catch (e) {
      setErrorMsg(uploadErrorText(e, up.error.uploadFailed, up.error.serverError));
      setErrorAboutFile(isAboutTheFile(e));
      setPhase("error");
    }
  }

  // Accept mapping and start analysis
  async function handleAcceptMapping() {
    if (!selectedFile || !validation) return;
    setPhase("uploading");
    try {
      // Read file as base64
      const arrayBuffer = await selectedFile.arrayBuffer();
      const uint8 = new Uint8Array(arrayBuffer);
      let binary = "";
      uint8.forEach((b) => { binary += String.fromCharCode(b); });
      const base64 = btoa(binary);

      const result = await acceptColumnMapping({
        filename: selectedFile.name,
        column_mapping: columnMapping,
        csv_content: base64,
        encoding: validation.encoding,
        client_id: clientId,
      });
      setJobId(result.job_id);
      setPhase("done");
    } catch (e) {
      setErrorMsg(uploadErrorText(e, up.error.uploadFailed, up.error.serverError));
      setErrorAboutFile(isAboutTheFile(e));
      setPhase("error");
    }
  }

  // Navigate to results
  function goToDashboard() {
    if (jobId) router.push(`${POST_UPLOAD_ROUTE}?job=${jobId}`);
  }

  const [uploadMode, setUploadMode] = useState<"single" | "batch">("single");
  const canUpload = useCan("upload").allowed; // a read-only member neither uploads nor reads the allowance
  const allowance = useUploadAllowance(canUpload);

  return (
    <main className="mx-auto max-w-screen-md space-y-6 p-4 sm:p-6 lg:p-8">

      {/* Whose books these are. An accountant working through forty companies
          must not have to remember which tab they are on. */}
      {clientId && (
        <div className="flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/5 p-3 text-sm">
          <Building2 className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
          <span>
            {up.clientBanner.fileFor.split("{client}")[0]}
            <strong>{clientName ?? up.clientBanner.selectedClient}</strong>
            {up.clientBanner.fileFor.split("{client}")[1]}
          </span>
          <Link
            href="/smmm"
            className="ml-auto text-xs text-muted-foreground hover:text-foreground"
          >
            {up.clientBanner.change}
          </Link>
        </div>
      )}

      {/* Quick Demo One-Click Onboarding */}
      <QuickDemoBanner />

      {/* What is left of this month's files, where the files are chosen (both modes). */}
      {canUpload && allowance.hak && <UploadAllowanceNote hak={allowance.hak} />}

      {/* Mode tabs */}
      <div className="flex items-center gap-1 rounded-lg border border-border bg-card p-1" role="tablist" aria-label={up.modeTabs.aria}>
        <button
          role="tab"
          aria-selected={uploadMode === "single"}
          onClick={() => setUploadMode("single")}
          className={cn(
            "flex flex-1 items-center justify-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors",
            uploadMode === "single"
              ? "bg-primary/10 text-primary"
              : "text-muted-foreground hover:text-foreground"
          )}
        >
          <Upload className="h-4 w-4" aria-hidden="true" />
          {up.modeTabs.single}
        </button>
        <button
          role="tab"
          aria-selected={uploadMode === "batch"}
          onClick={() => setUploadMode("batch")}
          className={cn(
            "flex flex-1 items-center justify-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors",
            uploadMode === "batch"
              ? "bg-primary/10 text-primary"
              : "text-muted-foreground hover:text-foreground"
          )}
        >
          <Files className="h-4 w-4" aria-hidden="true" />
          {up.modeTabs.batch}
        </button>
      </div>

      {/* Batch mode panel */}
      {uploadMode === "batch" && (
        <div className="rounded-xl border border-border bg-card p-5">
          <MultiBatchUpload />
        </div>
      )}

      {/* Single mode — existing flow (hidden when batch is active) */}
      {uploadMode === "single" && (<>
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{up.title}</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {up.subtitle.replace("{formats}", UPLOAD_FORMATS_WORDS)}
        </p>
      </div>

      {/* Sample statements of the fictitious sample company, for testers without data of their own. */}
      <div className="rounded-lg border border-border bg-card px-4 py-3" data-testid="sample-statements">
        <p className="text-sm font-medium">{up.sampleStatements.title}</p>
        <p className="mt-1 text-xs text-muted-foreground">{up.sampleStatements.body}</p>
        <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs">
          <a href="/ornek-ekstre/ornek_ticaret_tl_hesap.csv" download className="text-primary underline underline-offset-2">
            {up.sampleStatements.tl}
          </a>
          <a href="/ornek-ekstre/ornek_ticaret_usd_hesap.csv" download className="text-primary underline underline-offset-2">
            {up.sampleStatements.usd}
          </a>
        </div>
      </div>

      {/* ── Drop zone ────────────────────────────────────────────────────── */}
      {(phase === "idle" || phase === "error") && (
        <DropZone onFile={handleFile} loading={false} />
      )}

      {phase === "validating" && (
        <DropZone onFile={() => {}} loading={true} />
      )}

      {/* ── Error state ───────────────────────────────────────────────────── */}
      {phase === "error" && errorMsg && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/20 bg-destructive/8 px-4 py-3.5 text-sm text-destructive space-y-2"
        >
          <p className="font-medium">{errorMsg}</p>
          {errorAboutFile && (
            <ul className="text-xs text-destructive/80 space-y-0.5 list-disc list-inside">
              <li>{up.error.formatsLabel} <strong>{UPLOAD_FORMATS_TEXT}</strong></li>
              <li>{up.error.maxSizeLabel} <strong>{UPLOAD_MAX_MB} MB</strong></li>
              <li>{up.error.supportedExports}</li>
              <li>{up.error.retryAsCsv}</li>
            </ul>
          )}
        </div>
      )}

      {/* ── Review phase ──────────────────────────────────────────────────── */}
      {phase === "review" && validation && (
        <div className="space-y-5" role="region" aria-label={up.review.regionAria}>

          {/* Health score card */}
          <div className={cn(
            "rounded-xl border p-5",
            healthBorder(validation.health_score),
            healthBg(validation.health_score)
          )}>
            <div className="flex items-start gap-5">
              <HealthScoreRing score={validation.health_score} label={validation.health_label} />
              <div className="flex-1 space-y-2">
                <div>
                  <p className="font-semibold">{validation.summary}</p>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    <span title={up.review.encodingTitle.replace("{value}", validation.encoding)}>
                      {isUtf8(validation.encoding) ? up.review.encodingOk : up.review.encodingOther}
                    </span>{" "}
                    · {up.review.delimiter}:{" "}
                    {validation.delimiter === "\t" ? "TAB" : `"${validation.delimiter}"`}
                  </p>
                </div>
                <ul className="space-y-1">
                  {validation.recommendations.map((r, i) => (
                    <li key={i} className="flex items-start gap-1.5 text-sm">
                      <span className="mt-0.5 text-xs">•</span>
                      <span>{r}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          {/* Issues */}
          <IssueList validation={validation} />

          {/* Column mapping (DQ-2) */}
          <div>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-semibold">{up.mapping.heading}</h2>
              <p className="text-xs text-muted-foreground">
                {up.mapping.hint}
              </p>
            </div>
            <div className="space-y-2">
              {validation.columns.map((col) => (
                <ColumnMappingRow
                  key={col.name}
                  col={col}
                  mappedField={columnMapping[col.mapped_field ?? ""] ? col.mapped_field ?? "" : ""}
                  onChange={(field) => {
                    const newMapping = { ...columnMapping };
                    // Remove old binding for this column
                    Object.keys(newMapping).forEach((k) => {
                      if (newMapping[k] === col.raw_name) delete newMapping[k];
                    });
                    if (field) newMapping[field] = col.raw_name;
                    setColumnMapping(newMapping);
                  }}
                />
              ))}
            </div>
          </div>

          {/* Actions */}
          <div className="flex flex-col gap-2 sm:flex-row sm:justify-end">
            {/* Re-upload different file */}
            <button
              onClick={() => { setPhase("idle"); setValidation(null); }}
              className="h-10 rounded-lg border border-border px-5 text-sm font-medium transition-colors hover:bg-muted press-feedback"
            >
              {up.review.differentFile}
            </button>

            {/* Force upload even with low score */}
            {validation.health_score < 75 && (
              <button
                onClick={handleForceUpload}
                className="h-10 rounded-lg border border-amber-500/30 bg-amber-500/8 px-5 text-sm font-medium text-amber-300 transition-colors hover:bg-amber-500/15 press-feedback"
              >
                {up.review.uploadAnyway}
              </button>
            )}

            {/* Primary: accept mapping + upload */}
            <button
              onClick={handleAcceptMapping}
              disabled={!columnMapping.date || !columnMapping.amount}
              className={cn(
                "h-10 rounded-lg px-5 text-sm font-semibold transition-opacity press-feedback",
                "bg-primary text-primary-foreground hover:opacity-90",
                "disabled:pointer-events-none disabled:opacity-50"
              )}
            >
              {up.mapping.confirm}
              <ArrowRight className="ml-1.5 inline h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          {(!columnMapping.date || !columnMapping.amount) && (
            <p className="text-center text-xs text-amber-400">
              {up.mapping.needDateAmount}
            </p>
          )}
        </div>
      )}

      {/* ── Uploading ─────────────────────────────────────────────────────── */}
      {phase === "uploading" && (
        <div className="flex flex-col items-center gap-4 rounded-xl border border-border py-12">
          <RefreshCw className="h-8 w-8 animate-spin text-primary" aria-hidden="true" />
          <div className="text-center">
            <p className="font-semibold">{up.uploading.heading}</p>
            <p className="mt-1 text-sm text-muted-foreground">{up.uploading.body}</p>
          </div>
        </div>
      )}

      {/* ── Success — auto-redirects after 1.2s ──────────────────────────── */}
      {phase === "done" && jobId && (
        <div className="flex flex-col items-center gap-5 rounded-xl border border-emerald-500/30 bg-emerald-500/8 py-12">
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-emerald-500/20">
            <CheckCircle2 className="h-8 w-8 text-emerald-400" aria-hidden="true" />
          </div>
          <div className="text-center">
            <p className="text-xl font-bold text-emerald-400">{up.done.heading}</p>
            <p className="mt-1 text-sm text-muted-foreground">
              {up.done.body}
            </p>
          </div>
          <IngestCounts ingest={ingestCounts.data?.ingest} />
          <LedgerUpdateNotice
            state={ingestCounts.data?.ledger_pending ? "guncelleniyor" : ingestCounts.data?.ledger_stalled ? "takildi" : null}
          />
          {/* Fallback manual button in case redirect is slow */}
          <button
            onClick={goToDashboard}
            className="h-10 rounded-lg bg-primary px-8 text-sm font-semibold text-primary-foreground transition-opacity hover:opacity-90 press-feedback"
          >
            {up.done.goTo}
            <ArrowRight className="ml-1.5 inline h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      )}</>)}
    </main>
  );
}
