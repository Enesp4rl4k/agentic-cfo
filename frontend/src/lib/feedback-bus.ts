/**
 * The feedback widget is mounted once, in the dashboard shell. Anything else (the error page)
 * opens it through this event instead of importing it, so the widget stays the only owner of the form.
 */
export const FEEDBACK_OPEN_EVENT = "app:open-feedback";

export interface FeedbackPrefill {
  /** Text placed in the comment box; the person can edit or delete it before sending. */
  comment?: string;
}

export function openFeedback(prefill: FeedbackPrefill = {}): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<FeedbackPrefill>(FEEDBACK_OPEN_EVENT, { detail: prefill }));
}

/**
 * A short, non-personal summary of a caught render error: error type, Next's digest and the page
 * path, nothing else. The message and the stack can contain data (amounts, names), so they are
 * never read here. Anything that is not a plain identifier is replaced by a dash: shown as missing.
 */
export function summarizeError(
  template: string,
  error: { name?: string; digest?: string },
  pathname: string,
): string {
  const name = /^[A-Za-z]{1,40}$/.test(error.name ?? "") ? (error.name as string) : "-";
  const digest = /^[\w-]{1,40}$/.test(error.digest ?? "") ? (error.digest as string) : "-";
  const path = (pathname || "/").split(/[?#]/)[0].slice(0, 80);
  return template.replace("{path}", path).replace("{name}", name).replace("{digest}", digest);
}
