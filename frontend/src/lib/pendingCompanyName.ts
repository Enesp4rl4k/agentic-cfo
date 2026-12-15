/**
 * The company name typed on the sign-up page, kept until the setup page asks for it.
 *
 * With e-mail verification the account cannot sign in until the link is opened, so the company is created on the
 * first sign-in afterwards (the setup page). The name typed at sign-up used to be thrown away and asked again. It is
 * kept in this browser only (never sent anywhere before the person presses save there) and removed once the company
 * exists. It prefills a field the person can still change.
 */
const KEY = "tiphys.pending-company-name";

export function rememberCompanyName(name: string): void {
  try {
    const clean = name.trim();
    if (clean) window.localStorage.setItem(KEY, clean);
  } catch {
    // Storage may be blocked: the setup page then simply asks.
  }
}

export function pendingCompanyName(): string {
  try {
    return window.localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

export function forgetCompanyName(): void {
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    // nothing to remove
  }
}
