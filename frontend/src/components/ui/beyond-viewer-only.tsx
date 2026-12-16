"use client";

import type { ReactNode } from "react";
import { useSession } from "next-auth/react";
import { NoPermissionNotice } from "@/components/ui/no-permission-notice";
import { isReadOnlyViewer } from "@/lib/roles";

/**
 * A screen a read-only member (`viewer`) may not use: the server would answer 403 to every request it makes, so it
 * is not rendered, nothing is asked, and the standard no-permission sentence says why. While the session is still
 * loading the role is not known and nothing is asked yet. The server stays the gate (`VIEWER_READ_ROUTES`).
 */
export function BeyondViewerOnly({ children }: Readonly<{ children: ReactNode }>) {
  const { data, status } = useSession();
  if (status === "loading") return null;
  if (isReadOnlyViewer(data?.user?.role)) return <NoPermissionNotice className="p-6" />;
  return <>{children}</>;
}
