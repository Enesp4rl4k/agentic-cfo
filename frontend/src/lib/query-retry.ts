/**
 * Whether the shared query client asks again after a failure. A 401/403 is an answer, not a hiccup: asking again
 * gets the same one (a refused route stays refused), so only transient failures are retried, once.
 */
export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  const status = (error as { status?: number } | null)?.status;
  if (status === 401 || status === 403) return false;
  return failureCount < 1;
}
