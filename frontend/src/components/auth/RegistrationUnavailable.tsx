"use client";

import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";

/**
 * What the sign-up page says instead of a form that would create an account nobody could ever open: the server says
 * (`unavailable`) that no verification e-mail can be sent. The sentence is the server's own; nothing is invented.
 */
export function RegistrationUnavailable({ message }: Readonly<{ message: string }>) {
  const { t } = useI18n();
  return (
    <div role="status" className="space-y-3 rounded-lg border border-border bg-muted/30 p-5" data-testid="registration-unavailable">
      <h1 className="m-0 text-xl font-bold tracking-tight">{message}</h1>
      <Link href="/auth/login" className="text-sm font-semibold text-primary underline-offset-4 hover:underline">
        {t.inviteOnly.signIn}
      </Link>
    </div>
  );
}
