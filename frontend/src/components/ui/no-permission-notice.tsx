"use client";

/**
 * A refused request is not an empty list. When the server answers 403 for a
 * section the person's role may not read, the section says so — "no
 * permission, your role: X" — instead of falling through to its "nothing here
 * yet" text, which would claim the data does not exist.
 *
 * `RequestFailureNotice` is the one branch a list needs: 403 -> the permission
 * sentence, anything else -> the caller's own failure sentence. A 401 never
 * gets here: the API client already signs the person out and redirects.
 */
import { useSession } from "next-auth/react";

import { useI18n } from "@/hooks/useI18n";
import { isForbidden } from "@/lib/forbidden";
import { cn } from "@/lib/utils";

export function NoPermissionNotice({ className }: Readonly<{ className?: string }>) {
  const { t } = useI18n();
  const { data } = useSession();
  const role = data?.user?.role;
  const label = role ? ((t.orgSwitcher.roles as Record<string, string | undefined>)[role] ?? role) : null;
  const text = label ? t.roleGate.noSectionRole.replace("{role}", label) : t.roleGate.noSection;
  return (
    <p data-testid="no-permission" className={cn("m-0 text-sm text-muted-foreground", className)}>
      {text}
    </p>
  );
}

export function RequestFailureNotice({
  error,
  message,
  className,
}: Readonly<{ error: unknown; message: string; className?: string }>) {
  if (isForbidden(error)) return <NoPermissionNotice className={className} />;
  return (
    <p role="alert" className={cn("m-0 text-sm text-destructive", className)}>
      {message}
    </p>
  );
}
