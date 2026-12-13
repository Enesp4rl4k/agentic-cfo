"use client";

/**
 * The last safety net: the root layout (or the providers around every page) itself threw, so `error.tsx`
 * cannot catch it and, without this file, the person sees a blank page.
 *
 * It replaces the root layout, so it renders its own <html>/<body> and runs OUTSIDE every provider:
 * `useI18n()` (which reads the organisation through React Query) cannot be used here. The words come from
 * the same message files, picked by the locale the app cached in localStorage (Turkish when there is none),
 * and nothing here may depend on the data layer, auth or the router, because those are what may have failed.
 */
import { useEffect, useState } from "react";
import { DEFAULT_APP_LOCALE, LOCALE_COOKIE_KEY, detectInitialLocale, getMessages, type AppLocale } from "@/lib/i18n";
import "@/styles/globals.css";

function cachedLocale(): AppLocale {
  try {
    return detectInitialLocale(window.localStorage.getItem(LOCALE_COOKIE_KEY));
  } catch {
    return DEFAULT_APP_LOCALE; // storage disabled
  }
}

export default function GlobalError({ error, reset }: Readonly<{ error: Error & { digest?: string }; reset: () => void }>) {
  // Turkish on the first paint (server and client agree), the cached choice right after.
  const [locale, setLocale] = useState<AppLocale>(DEFAULT_APP_LOCALE);
  useEffect(() => setLocale(cachedLocale()), []);
  const copy = getMessages(locale).globalError;

  return (
    <html lang={locale}>
      <body>
        <main
          role="alert"
          data-error-boundary="global"
          className="flex min-h-screen flex-col items-center justify-center gap-3 bg-background p-6 text-center text-foreground"
        >
          <h1 className="m-0 text-xl font-semibold">{copy.title}</h1>
          <p className="m-0 max-w-md text-sm text-muted-foreground">{copy.body}</p>
          {error.digest && <p className="m-0 font-mono text-xs text-muted-foreground">{copy.ref.replace("{digest}", error.digest)}</p>}
          <button
            type="button"
            onClick={reset}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
          >
            {copy.retry}
          </button>
        </main>
      </body>
    </html>
  );
}
