/**
 * Where the app sends people.
 *
 * `/` is the marketing landing page. It used to be the dashboard, and when the
 * landing page took the route every default that pointed at `/` quietly became
 * "go and read the pitch". That has now been found three times: after an
 * upload, after signing in, and on a role denial. So the destinations live
 * here, named, instead of being spelled `"/"` in each place that needs one.
 *
 * `(dashboard)` is a route *group* — it is not a URL segment, so there is no
 * `/dashboard` page to fall back to. Every route below is one that exists.
 */

/**
 * First screen of the product for a signed-in user. Not a page of content: `/ana-ekran` looks at whether the
 * company has a finished analysis and sends it on (see `homeAfterSignIn`), so the customer path is the first
 * thing anyone sees, not the operator-style Command Center.
 */
export const APP_HOME = "/ana-ekran";

/** The guide for a company that has nothing analysed yet. */
export const FIRST_STEPS_ROUTE = "/baslangic";

/**
 * The week on one screen (cash, payments, collections, what waits for the owner): the first screen of the menu's
 * weekly loop and where the owner's weekly decision lives. A read-only member starts here too.
 */
export const WEEK_ROUTE = "/bu-hafta";

/** The week as an A4 sheet to print or save as PDF. Its layout draws no menu around it (see the dashboard layout). */
export const WEEK_PRINT_ROUTE = "/bu-hafta/yazdir";

/** Who decided what and when; its CSV and Excel files are the decision history's exports. */
export const DECISIONS_ROUTE = "/kararlar";

/** The customer's everyday screen once there is an analysis: the week. The cash radar is one click inside it. */
export const DAILY_ROUTE = WEEK_ROUTE;

/** How long `/ana-ekran` waits for the first-steps answer before it opens the daily screen anyway. */
export const HOME_DECISION_MS = 4000;

/** Where APP_HOME sends a company with `finished` completed analyses; unknown (null) goes to the week. */
export function homeAfterSignIn(finished: number | null, role?: string | null): string {
  // A read-only member (an invited accountant) has no documents to bring: the first-steps guide is not theirs.
  if (role === "viewer") return WEEK_ROUTE;
  return finished === 0 ? FIRST_STEPS_ROUTE : DAILY_ROUTE;
}

/**
 * Where an entry of the menu's "Son analizler" list goes, carrying its job id: the reports of that upload. It used to
 * be "/?job=", the marketing landing page, so a signed-in owner was shown the sign-up page from their own menu.
 */
export const RECENT_ANALYSIS_ROUTE = "/reports";

/** Where an upload lands, carrying its job id. */
export const POST_UPLOAD_ROUTE = "/pnl";

/** Where someone goes when their role does not allow the page they asked for. */
export const ACCESS_DENIED_ROUTE = APP_HOME;
