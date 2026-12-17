"use client";

import { useEffect, useRef, useState, FormEvent } from "react";
import { useRouter } from "next/navigation";
import { signIn } from "next-auth/react";
import {
  Eye, EyeOff, Loader2, ArrowRight, Building2,
  CheckCircle2, Users, TrendingUp,
} from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { AuthBrandPanel } from "@/components/auth/AuthBrandPanel";
import { Logo } from "@/components/ui/logo";
import { InviteOnlyNotice } from "@/components/auth/InviteOnlyNotice";
import { RegistrationUnavailable } from "@/components/auth/RegistrationUnavailable";
import { useI18n } from "@/hooks/useI18n";
import { rememberCompanyName } from "@/lib/pendingCompanyName";
import {
  accountStepErrors, firstInvalid, registerFailure,
  type RegisterErrorKey, type RegisterField, type RegisterFailure,
} from "@/lib/registerErrors";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type Step = "account" | "workspace" | "verify";

const BRAND_FEATURES = [
  { icon: TrendingUp, text: "Banka ekstrenizden nakit radarı" },
  { icon: Users,      text: "Önerileri siz onaylarsınız" },
  { icon: CheckCircle2, text: "Eksik veri eksik olarak gösterilir" },
];

export default function RegisterPage() {
  const router = useRouter();
  const { t } = useI18n();

  const [email, setEmail]       = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [orgName, setOrgName]   = useState("");
  const [step, setStep]         = useState<Step>("account");
  const [loading, setLoading]   = useState(false);
  const [error, setError]       = useState<string | null>(null);
  // Who may sign up (REGISTRATION_MODE). Unknown (the call failed) shows the form: the API refuses anyway.
  const [policy, setPolicy]     = useState<{ open: boolean; contact: string | null; unavailable: string | null } | null>(null);
  // Said by the API when no e-mail can really be delivered (development recording, no mail sender).
  const [mailNotice, setMailNotice] = useState<string | null>(null);
  // "live" | "dev_recorded" | "not_configured": whether the verification e-mail really leaves (the API's own fact).
  const [mailDelivery, setMailDelivery] = useState<string>("live");
  // What the API (or the page, before sending) said about each field, and the field to put the cursor in.
  const [fieldErrors, setFieldErrors] = useState<RegisterFailure["fields"]>({});
  const [focusField, setFocusField] = useState<RegisterField | null>(null);
  const refs = useRef<Record<RegisterField, HTMLInputElement | null>>({ fullName: null, email: null, password: null });
  const words = t.firstRun.registerErrors;
  const say = (key: RegisterErrorKey) => words[key];

  useEffect(() => {
    if (step === "account" && focusField) {
      refs.current[focusField]?.focus();
      setFocusField(null);
    }
  }, [step, focusField]);

  function showFailure(failure: RegisterFailure) {
    setFieldErrors(failure.fields);
    setPassword("");  // the password is never kept after a refusal
    setError(failure.general ? say(failure.general) : words.fixBelow);
    setStep("account");
    setFocusField(firstInvalid(failure.fields) ?? "email");
  }

  useEffect(() => {
    let cancelled = false;
    fetch(`${API_BASE}/api/v1/auth/registration`)
      .then((res) => res.json())
      .then((body) => {
        if (!cancelled && body?.data) setPolicy({ open: Boolean(body.data.open), contact: body.data.contact ?? null, unavailable: body.data.unavailable ?? null });
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleAccountStep(e: FormEvent) {
    e.preventDefault();
    const found = accountStepErrors({ fullName, email, password });
    setFieldErrors(found);
    const first = firstInvalid(found);
    if (first) {
      setError(null);
      refs.current[first]?.focus();
      return;
    }
    setError(null);
    setStep("workspace");
  }

  async function handleWorkspaceStep(e: FormEvent) {
    e.preventDefault();
    if (!orgName) return;

    setLoading(true);
    setError(null);

    try {
      const regRes = await fetch(`${API_BASE}/api/v1/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        // The API assigns the initial analyst role server-side; clients must
        // not submit privilege fields during public registration.
        body: JSON.stringify({ email, password, full_name: fullName }),
      });
      if (regRes.status === 503) {
        // The server cannot send the verification e-mail: nothing was created, and the page says so in its words.
        const refused = await regRes.json().catch(() => null);
        if (refused?.data?.state === "mail_unavailable" && refused?.error) {
          setPolicy({ open: false, contact: null, unavailable: String(refused.error) });
          return;
        }
        showFailure(registerFailure(regRes.status, refused));
        return;
      }
      if (!regRes.ok) {
        showFailure(registerFailure(regRes.status, await regRes.json().catch(() => null)));
        return;
      }

      const registered = await regRes.json().catch(() => null);
      if (registered?.data?.verification_required) {
        // The account cannot sign in before its address is verified: the workspace is created on the
        // first sign-in after that (the onboarding page does it).
        setMailNotice(registered?.data?.mail_notice ?? null);
        setMailDelivery(String(registered?.data?.mail_delivery ?? "live"));
        // Kept in this browser for the setup page, which asks for the company name after the first sign-in.
        rememberCompanyName(orgName);
        setStep("verify");
        return;
      }

      const loginRes = await signIn("credentials", { email, password, redirect: false });
      if (loginRes?.error) throw new Error("Giriş başarısız.");

      const tokenRes = await fetch(`${API_BASE}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const tokenData = await tokenRes.json();
      const accessToken = tokenData?.data?.access_token;

      if (accessToken) {
        await fetch(`${API_BASE}/api/v1/org/create`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Authorization: `Bearer ${accessToken}` },
          body: JSON.stringify({ name: orgName }),
        });
        // The session was signed in before the workspace existed, as an
        // analyst with no organisation. Sign in again so its role and
        // organisation are the owner's.
        await signIn("credentials", { email, password, redirect: false });
      }

      // "/" is the marketing landing page (see lib/routes.ts). Someone who has
      // just signed up goes to the setup steps instead.
      router.push("/baslangic");
      router.refresh();
    } catch (err) {
      if (err instanceof TypeError) {  // fetch could not reach the server
        setError(words.unreachable);
        return;
      }
      setError(err instanceof Error ? err.message : words.general);
      setStep("account");
    } finally {
      setLoading(false);
    }
  }

  if (policy && !policy.open) {
    return (
      <div className="flex min-h-screen">
        <AuthBrandPanel items={BRAND_FEATURES} />
        <div className="flex flex-1 flex-col items-center justify-center px-4 py-12 sm:px-8">
          <div className="w-full max-w-sm">
            {policy.unavailable ? <RegistrationUnavailable message={policy.unavailable} /> : <InviteOnlyNotice contact={policy.contact} />}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen">

      {/* ── Left: brand panel ──────────────────────────────────────────────── */}
      <AuthBrandPanel items={BRAND_FEATURES} />

      {/* ── Right: register form ────────────────────────────────────────────── */}
      <div className="flex flex-1 flex-col items-center justify-center px-4 py-12 sm:px-8">
        <div className="w-full max-w-sm">

          {/* Mobile logo */}
          <div className="mb-6 flex justify-center lg:hidden">
            <Link href="/" className="rounded-md text-foreground"><Logo size="lg" /></Link>
          </div>

          {/* Header */}
          <div className="mb-6">
            <h1 className="text-2xl font-bold tracking-tight">
              {step === "workspace" ? t.firstRun.registerSteps.companyTitle : "Hesap Oluştur"}
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              {step === "workspace"
                ? "Ekibiniz için bir isim girin"
                : "Hesabınızı oluşturun"}
            </p>
          </div>

          {/* Step indicator */}
          <div className="mb-6 flex items-center gap-2">
            {(["account", "workspace"] as Step[]).map((s, i) => (
              <div key={s} className="flex items-center gap-2">
                <div
                  className={cn(
                    "flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold transition-colors",
                    s === step
                      ? "bg-primary text-primary-foreground"
                      : step === "workspace" && s === "account"
                      ? "bg-emerald-500 text-white"
                      : "bg-muted text-muted-foreground"
                  )}
                  aria-label={`Adım ${i + 1}`}
                >
                  {step === "workspace" && s === "account" ? "✓" : i + 1}
                </div>
                <span className="text-xs text-muted-foreground">
                  {s === "account" ? t.firstRun.registerSteps.account : t.firstRun.registerSteps.company}
                </span>
                {i === 0 && (
                  <div className={cn("h-px w-6", step === "workspace" ? "bg-emerald-500" : "bg-border")} />
                )}
              </div>
            ))}
          </div>

          {/* Error */}
          {error && (
            <div
              role="alert"
              className="mb-4 rounded-lg border border-destructive/20 bg-destructive/8 px-3.5 py-2.5 text-sm text-destructive"
            >
              {error}
            </div>
          )}

          {/* Step 1: account */}
          {step === "account" && (
            <form onSubmit={handleAccountStep} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <label htmlFor="fullName" className="text-xs font-medium text-foreground/80">
                  Ad Soyad
                </label>
                <input
                  id="fullName"
                  ref={(el) => { refs.current.fullName = el; }}
                  aria-invalid={fieldErrors.fullName ? true : undefined}
                  aria-describedby={fieldErrors.fullName ? "fullName-error" : undefined}
                  // Browser extensions and automation write attributes (caret-color, autofill marks) onto form fields before React
                  // has hydrated them; that is not a difference in our markup.
                  suppressHydrationWarning
                  type="text"
                  autoComplete="name"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder={t.firstRun.registerSteps.fullNamePlaceholder}
                  className={cn(
                    "h-10 w-full rounded-lg border border-border bg-muted/30 px-3.5 text-sm",
                    "placeholder:text-muted-foreground",
                    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:border-transparent",
                    "transition-colors"
                  )}
                />
                {fieldErrors.fullName && <p id="fullName-error" className="text-xs text-destructive">{say(fieldErrors.fullName)}</p>}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="email" className="text-xs font-medium text-foreground/80">
                  E-posta
                </label>
                <input
                  id="email"
                  ref={(el) => { refs.current.email = el; }}
                  aria-invalid={fieldErrors.email ? true : undefined}
                  aria-describedby={fieldErrors.email ? "email-error" : undefined}
                  suppressHydrationWarning
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="siz@sirket.com"
                  className={cn(
                    "h-10 w-full rounded-lg border border-border bg-muted/30 px-3.5 text-sm",
                    "placeholder:text-muted-foreground",
                    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:border-transparent",
                    "transition-colors"
                  )}
                />
                {fieldErrors.email && <p id="email-error" className="text-xs text-destructive">{say(fieldErrors.email)}</p>}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="password" className="text-xs font-medium text-foreground/80">
                  Şifre
                </label>
                <div className="relative">
                  <input
                    id="password"
                    ref={(el) => { refs.current.password = el; }}
                    aria-invalid={fieldErrors.password ? true : undefined}
                    aria-describedby={fieldErrors.password ? "password-error" : undefined}
                    suppressHydrationWarning
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="En az 8 karakter"
                    className={cn(
                      "h-10 w-full rounded-lg border border-border bg-muted/30 px-3.5 pr-10 text-sm",
                      "placeholder:text-muted-foreground",
                      "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:border-transparent",
                      "transition-colors"
                    )}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none"
                    aria-label={showPassword ? "Şifreyi gizle" : "Şifreyi göster"}
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                {fieldErrors.password
                  ? <p id="password-error" className="text-xs text-destructive">{say(fieldErrors.password)}</p>
                  : password.length > 0 && password.length < 8 && <p className="text-xs text-destructive">En az 8 karakter gerekli</p>}
              </div>

              <button
                type="submit"
                disabled={!email || !password || !fullName || password.length < 8}
                className={cn(
                  "flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-primary text-sm font-semibold text-primary-foreground",
                  "transition-opacity hover:opacity-90",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
                  "disabled:pointer-events-none disabled:opacity-50",
                  "press-feedback"
                )}
              >
                Devam Et
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>
            </form>
          )}

          {/* Step 2: workspace */}
          {step === "verify" && (
            <div role="status" className="space-y-3 rounded-lg border border-border bg-muted/30 p-4">
              {mailDelivery === "live" ? (
                <>
                  <p className="m-0 text-sm font-semibold">{t.emailVerification.registered.title}</p>
                  <p className="m-0 text-sm text-muted-foreground">{t.emailVerification.registered.body}</p>
                  <Link href="/auth/verify-email" className="text-sm font-semibold text-primary underline-offset-4 hover:underline">
                    {t.emailVerification.registered.resend}
                  </Link>
                </>
              ) : (
                <>
                  {/* No mail leaves this deployment: "we sent" is never said, and the link is not offered again. */}
                  <p className="m-0 text-sm font-semibold">{t.emailVerification.notSent.title}</p>
                  <p className="m-0 text-sm text-muted-foreground">
                    {mailDelivery === "dev_recorded" ? t.emailVerification.notSent.recorded : t.emailVerification.notSent.body}
                  </p>
                  {mailNotice && <p className="m-0 text-sm font-medium">{mailNotice}</p>}
                </>
              )}
            </div>
          )}

          {step === "workspace" && (
            <form onSubmit={handleWorkspaceStep} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <label htmlFor="orgName" className="text-xs font-medium text-foreground/80">
                  {t.firstRun.registerSteps.companyNameLabel}
                </label>
                <div className="relative">
                  <Building2 className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
                  <input
                    id="orgName"
                    type="text"
                    required
                    autoFocus
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    placeholder={t.firstRun.registerSteps.companyNamePlaceholder}
                    className={cn(
                      "h-10 w-full rounded-lg border border-border bg-muted/30 pl-10 pr-3.5 text-sm",
                      "placeholder:text-muted-foreground",
                      "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:border-transparent",
                      "transition-colors"
                    )}
                  />
                </div>
                <p className="text-xs text-muted-foreground">
                  {t.firstRun.registerSteps.companyHint}
                </p>
              </div>

              <button
                type="submit"
                disabled={loading || !orgName}
                className={cn(
                  "flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-primary text-sm font-semibold text-primary-foreground",
                  "transition-opacity hover:opacity-90",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
                  "disabled:pointer-events-none disabled:opacity-50",
                  "press-feedback"
                )}
              >
                {loading
                  ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  : <ArrowRight className="h-4 w-4" aria-hidden="true" />
                }
                {loading ? "Oluşturuluyor…" : t.firstRun.registerSteps.createCompany}
              </button>

              <button
                type="button"
                onClick={() => setStep("account")}
                className="w-full text-center text-xs text-muted-foreground transition-colors hover:text-foreground"
              >
                ← Geri dön
              </button>
            </form>
          )}

          {/* Footer */}
          <p className="mt-6 text-center text-sm text-muted-foreground">
            Zaten hesabınız var mı?{" "}
            <Link
              href="/auth/login"
              className="font-semibold text-primary transition-opacity hover:opacity-80"
            >
              Giriş yapın
            </Link>
          </p>

          <p className="mt-3 text-center text-xs text-muted-foreground">
            {t.firstRun.registerSteps.termsNotPublished}
          </p>
        </div>
      </div>
    </div>
  );
}
