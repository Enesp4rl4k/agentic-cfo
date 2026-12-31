/**
 * The only GET routes a read-only member (`viewer`) is admitted to: the browser's copy of
 * `VIEWER_READ_ROUTES` in `backend/app/api/viewer_scope.py`. `backend/tests/test_viewer_read_only.py` fails
 * when the two lists differ, and `src/__tests__/viewer-shell.test.tsx` asserts that the app shell, rendered
 * for a viewer, asks for nothing outside it. Everything else answers 403, so the shell does not ask.
 */
export const VIEWER_READ_ROUTES: readonly string[] = [
  "/api/v1/ledger/cash-radar",
  "/api/v1/ledger/cash-radar.csv",
  "/api/v1/briefing/monday",
  "/api/v1/briefing/monday/deliveries",
  "/api/v1/ledger/receivable-chases",
  "/api/v1/auth/me",
  "/api/v1/org/me",
  "/api/v1/org/memberships",
  "/api/v1/smmm/workload",
  "/api/v1/privacy/notices",
  "/api/v1/privacy/my-data",
  "/api/v1/pilot/me",
];
