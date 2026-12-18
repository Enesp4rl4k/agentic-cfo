"use client";

import { useEffect, useState, FormEvent } from "react";
import { signIn } from "next-auth/react";
import { useRouter, useSearchParams } from "next/navigation";
import { APP_HOME } from "@/lib/routes";
import { safeCallbackPath } from "@/lib/safeCallback";
import { loginErrorMessage } from "@/lib/loginErrors";
import { GuestDemoButton } from "@/components/demo/GuestDemoButton";
import { AuthBrandPanel } from "@/components/auth/AuthBrandPanel";
import { Logo } from "@/components/ui/logo";
import { Eye, EyeOff, Loader2, ArrowRight, Shield, Zap, BarChart3 } from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { brand } from "@/lib/branding";
import { useI18n } from "@/hooks/useI18n";

// ── Brand panel feature list ──────────────────────────────────────────────────
const FEATURES = [
  { icon: Zap,       text: "Banka ekstrenizden nakit radarı" },
  { icon: BarChart3, text: "Önerileri siz onaylarsınız" },
  { icon: Shield,    text: "Eksik veri eksik olarak gösterilir" },
];

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ── SSO providers ─────────────────────────────────────────────────────────────
const SSO_PROVIDERS = [
  {
    id: "microsoft",
    label: "Microsoft ile devam et",
    icon: (
      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
        <rect x="0" y="0" width="8.5" height="8.5" fill="#F25022" />
        <rect x="9.5" y="0" width="8.5" height="8.5" fill="#7FBA00" />
        <rect x="0" y="9.5" width="8.5" height="8.5" fill="#00A4EF" />
        <rect x="9.5" y="9.5" width="8.5" height="8.5" fill="#FFB900" />
      </svg>
    ),
  },
  {
    id: "google",
    label: "Google ile devam et",
    icon: (
      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
        <path fill="#4285F4" d="M17.64 9.2c0-.637-.057-1.251-.164-1.84H9v3.481h4.844a4.14 4.14 0 0 1-1.796 2.716v2.259h2.908c1.702-1.567 2.684-3.875 2.684-6.615z" />
        <path fill="#34A853" d="M9 18c2.43 0 4.467-.806 5.956-2.18l-2.908-2.259c-.806.54-1.837.86-3.048.86-2.344 0-4.328-1.584-5.036-3.711H.957v2.332A8.997 8.997 0 0 0 9 18z" />
        <path fill="#FBBC05" d="M3.964 10.71A5.41 5.41 0 0 1 3.682 9c0-.593.102-1.17.282-1.71V4.958H.957A8.996 8.996 0 0 0 0 9c0 1.452.348 2.827.957 4.042l3.007-2.332z" />
        <path fill="#EA4335" d="M9 3.58c1.321 0 2.508.454 3.44 1.345l2.582-2.58C13.463.891 11.426 0 9 0A8.997 8.997 0 0 0 .957 4.958L3.964 7.29C4.672 5.163 6.656 3.58 9 3.58z" />
      </svg>
    ),
  },
];

export default function LoginPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  // Defaulting to "/" sent people who signed in straight to the marketing
  // page — the same trap as the post-upload redirect.
  // Only a path on this site is followed (an absolute link to another site would be an open redirect).
  const callbackUrl = safeCallbackPath(
    searchParams.get("callbackUrl"),
    APP_HOME,
    typeof window === "undefined" ? undefined : window.location.origin,
  );
  const sessionExpired = searchParams.get("reason") === "session_expired";

  const [email, setEmail]           = useState("");
  const [password, setPassword]     = useState("");
  const [showPassword, setShowPassword] = useState(false);
  // The server says which providers it has set up (none until it is told); a button for any other would do nothing.
  const [enabledSso, setEnabledSso] = useState<string[]>([]);
  useEffect(() => {
    let cancelled = false;
    Promise.resolve()
      .then(() => fetch(`${API_BASE}/api/v1/auth/sso/providers`))
      .then((res) => res.json())
      .then((body) => {
        const list = body?.data?.providers;
        if (!cancelled && Array.isArray(list)) setEnabledSso(list.map(String));
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);
  const offeredSso = SSO_PROVIDERS.filter((p) => enabledSso.includes(p.id));
  const [loading, setLoading]       = useState(false);
  const [error, setError]           = useState<string | null>(null);
  const [unverified, setUnverified] = useState(false);
  const { t } = useI18n();

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!email || !password) return;

    setLoading(true);
    setError(null);
    setUnverified(false);

    try {
      const result = await signIn("credentials", {
        email,
        password,
        redirect: false,
      });

      if (result?.error === "email_unverified") {
        setUnverified(true);
      } else if (result?.error) {
        setError(loginErrorMessage(result.error));
      } else {
        router.push(callbackUrl);
        router.refresh();
      }
    } catch {
      setError("Giriş yapılırken bir hata oluştu.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen">

      {/* ── Left: brand panel ──────────────────────────────────────────────── */}
      <AuthBrandPanel items={FEATURES} />

      {/* ── Right: login form ───────────────────────────────────────────────── */}
      <div className="flex flex-1 flex-col items-center justify-center px-4 py-12 sm:px-8">
        <div className="w-full max-w-sm">

          {/* Header */}
          <div className="mb-8 text-center lg:text-left">
            {/* Mobile logo */}
            <div className="mb-6 flex justify-center lg:hidden">
              <Link href="/" className="rounded-md text-foreground"><Logo size="lg" /></Link>
            </div>
            <h1 className="text-2xl font-bold tracking-tight">Tekrar Hoş Geldiniz</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Hesabınıza giriş yapın
            </p>
          </div>

          {sessionExpired && (
            <div
              role="status"
              data-testid="session-expired-notice"
              className="mb-5 rounded-lg border border-border bg-muted/30 px-3.5 py-2.5 text-sm"
            >
              {t.entry.sessionExpired}
            </div>
          )}

          {/* SSO buttons: only the providers this server has set up; none configured, nothing drawn. */}
          {offeredSso.length > 0 && (
          <div className="mb-5 space-y-2">
            {offeredSso.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => signIn(p.id)}
                className="flex h-10 w-full items-center justify-center gap-3 rounded-lg border border-border bg-card text-sm font-medium transition-colors hover:bg-muted press-feedback focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {p.icon}
                {p.label}
              </button>
            ))}
          </div>
          )}

          {/* Divider */}
          {offeredSso.length > 0 && (
          <div className="relative mb-5">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-border" />
            </div>
            <div className="relative flex justify-center">
              <span className="bg-background px-3 text-xs text-muted-foreground">
                veya e-posta ile
              </span>
            </div>
          </div>
          )}

          {/* Form */}
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {error && (
              <div
                role="alert"
                className="rounded-lg border border-destructive/20 bg-destructive/8 px-3.5 py-2.5 text-sm text-destructive"
              >
                {error}
              </div>
            )}

            {unverified && (
              <div
                role="alert"
                className="space-y-1.5 rounded-lg border border-border bg-muted/30 px-3.5 py-2.5 text-sm"
              >
                <p className="m-0">{t.emailVerification.unverified.body}</p>
                <Link href="/auth/verify-email" className="font-semibold text-primary underline-offset-4 hover:underline">
                  {t.emailVerification.unverified.resend}
                </Link>
              </div>
            )}

            {/* Email */}
            <div className="space-y-1.5">
              <label htmlFor="email" className="text-xs font-medium text-foreground/80">
                E-posta
              </label>
              <input
                id="email"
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
            </div>

            {/* Password */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label htmlFor="password" className="text-xs font-medium text-foreground/80">
                  Şifre
                </label>
                <a
                  href="/auth/forgot-password"
                  className="text-xs text-muted-foreground transition-colors hover:text-primary"
                >
                  Şifremi unuttum
                </a>
              </div>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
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
                  {showPassword
                    ? <EyeOff className="h-4 w-4" />
                    : <Eye className="h-4 w-4" />
                  }
                </button>
              </div>
            </div>

            {/* Submit */}
            <button
              type="submit"
              disabled={loading || !email || !password}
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
              {loading ? "Giriş yapılıyor…" : "Giriş Yap"}
            </button>
          </form>

          {/* Guest demo (D1) — try the product without signing up */}
          {/* The guest demo exists only where the backend runs in demo mode: a button that cannot work is not drawn. */}
          {process.env.NEXT_PUBLIC_DEMO_MODE === "true" && (
          <GuestDemoButton className="mt-5 flex h-10 w-full items-center justify-center gap-2 rounded-lg border border-border bg-card text-sm font-medium transition-colors hover:bg-muted press-feedback focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50">
            Kayıt olmadan demoyu dene
          </GuestDemoButton>
          )}

          {/* Footer */}
          <p className="mt-6 text-center text-sm text-muted-foreground">
            Hesabınız yok mu?{" "}
            <Link
              href="/auth/register"
              className="font-semibold text-primary transition-opacity hover:opacity-80"
            >
              Kayıt olun
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
