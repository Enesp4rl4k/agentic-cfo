"use client";

import { usePathname } from "next/navigation";
import { useSession } from "next-auth/react";

/**
 * True on the platform operator's page (/pilot) when the signed-in session has no company.
 *
 * An operator account may run the pilot without owning a company. Everything in the shell that belongs to a
 * company (its settings, waiting decisions, notifications) would then only answer 400 on every load and every
 * poll, so the shell skips those questions there. Nowhere else is anything skipped, and the page's own data
 * comes from operator-only endpoints that the server guards on its own.
 */
export function useOperatorWithoutCompany(): boolean {
  const { data: session } = useSession();
  const pathname = usePathname();
  return (pathname ?? "").startsWith("/pilot") && !session?.user?.orgId;
}
