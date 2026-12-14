"use client";

import { useSession } from "next-auth/react";
import { isReadOnlyViewer } from "@/lib/roles";

/**
 * May the shell ask for routes outside the viewer allowlist (`lib/viewer-routes.ts`)? False for a read-only
 * member, whom the server would answer 403, and while the session is still loading, when the role is not known
 * yet. The server stays the gate: this only stops the app asking questions it is sure to be refused.
 */
export function useBeyondViewerScope(): boolean {
  const { data, status } = useSession();
  return status !== "loading" && !isReadOnlyViewer(data?.user?.role);
}
