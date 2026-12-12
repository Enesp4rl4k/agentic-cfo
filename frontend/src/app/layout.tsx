import type { Metadata } from "next";
import { cookies, headers } from "next/headers";
import { Providers } from "@/app/providers";
import { brandFontVars } from "@/lib/brand-fonts";
import { brand, STORAGE_PREFIX } from "@/lib/branding";
import { detectInitialLocale, LOCALE_COOKIE_KEY, type AppLocale } from "@/lib/i18n";
import "@/styles/globals.css";

/**
 * Runs before first paint so a dark-theme visitor never sees a light flash, on every page.
 * Same rule as ThemeProvider: the saved choice wins, otherwise the system's.
 */
const THEME_SCRIPT =
  `try{var t=localStorage.getItem("${STORAGE_PREFIX}_theme")||"system";` +
  `var d=t==="dark"||(t==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);` +
  `document.documentElement.classList.toggle("dark",d)}catch(e){}`;

export const metadata: Metadata = {
  title: brand.name,
  description:
    "Şirketlerin nakit rotası, kendi belgelerinden çizilir. Her rakam, onu doğuran belgeye kadar izlenir.",
};

/**
 * First-paint locale, resolved on the server: the locale cookie wins (it
 * mirrors the last org-resolved value), the very first visit gets the Turkish
 * default. Flows into `Providers` so server HTML and hydration agree — role
 * headers never paint English first for a Turkish org (DESIGN.md locale
 * principle). The org row remains authoritative and DocumentLang corrects
 * `<html lang>` once it resolves.
 */
async function resolveInitialLocale(): Promise<AppLocale> {
  const localeCookie = (await cookies()).get(LOCALE_COOKIE_KEY)?.value ?? null;
  const acceptLanguage = (await headers()).get("accept-language") ?? "";
  const languages = acceptLanguage
    .split(",")
    .map((part) => part.split(";")[0].trim())
    .filter(Boolean);
  return detectInitialLocale(localeCookie, languages);
}

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const initialLocale = await resolveInitialLocale();
  // Per-request CSP nonce set by src/middleware.ts; absent only where the middleware did not run (unit tests).
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang={initialLocale} suppressHydrationWarning>
      <body className={`${brandFontVars} font-sans`}>
        <script nonce={nonce} suppressHydrationWarning dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <Providers initialLocale={initialLocale}>{children}</Providers>
      </body>
    </html>
  );
}
