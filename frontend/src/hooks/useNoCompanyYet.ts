"use client";

import { useSession } from "next-auth/react";
import { usePathname } from "next/navigation";
import { useOperatorWithoutCompany } from "@/hooks/useOperatorWithoutCompany";

/** The pages where someone who has just registered, and has no company yet, lands: the entry screen and the one that names the company. */
export const FIRST_RUN_PATHS = ["/ana-ekran", "/baslangic"] as const;

/**
 * True where the shell must not ask a company's questions because there is no company yet: the operator's page
 * without one (`useOperatorWithoutCompany`), and the entry and setup pages for a session that carries no organisation.
 *
 * A new account is signed in before its company exists, so on the setup page every company question (settings,
 * waiting decisions, notifications) could only answer 400. Once the company is created the session is refreshed
 * (`useSession().update()`), carries the organisation, and this turns false: the questions are asked then.
 * Nowhere else is anything skipped.
 */
export function useNoCompanyYet(): boolean {
  const { data: session } = useSession();
  const pathname = usePathname();
  const operator = useOperatorWithoutCompany();
  return operator || (FIRST_RUN_PATHS.some((p) => (pathname ?? "").startsWith(p)) && !session?.user?.orgId);
}
