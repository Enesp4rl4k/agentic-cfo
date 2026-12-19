"use client";

import { useId, type ReactNode } from "react";
import Link from "next/link";
import { RetryError } from "@/components/ui/retry-error";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";

/** What a section needs to know about the query that feeds it. */
export type SectionQuery = { isLoading: boolean; isError: boolean; refetch: () => unknown; unavailable?: string | null };

/**
 * One section of /bu-hafta with its own loading, error and empty states. A section that cannot load says so
 * and offers a retry; it never takes the page or its neighbours down with it.
 */
export function Section({
  title,
  link,
  query,
  empty,
  failedText,
  children,
}: Readonly<{
  title: string;
  link?: { href: string; label: string };
  query: SectionQuery;
  /** The text for "nothing here"; when given and the section has nothing, it replaces the content. */
  empty?: string | null;
  /** A heading of its own for the error card, when the generic one would be ambiguous beside other sections. */
  failedText?: string;
  children?: ReactNode;
}>) {
  const { t } = useI18n();
  const copy = t.buHafta;
  const id = useId();
  let body: ReactNode = children;
  if (query.isLoading) {
    body = <Card className="p-4"><p role="status" className="m-0 text-sm text-muted-foreground">{copy.loading}</p></Card>;
  } else if (query.isError) {
    // A radar that answered "hesaplanamadı: <neden>" says why, in the server's own words.
    const message = query.unavailable ? `${failedText ?? copy.failed} ${query.unavailable.charAt(0).toUpperCase()}${query.unavailable.slice(1)}.` : (failedText ?? copy.failed);
    body = (
      <Card className="p-4"><RetryError message={message} onRetry={() => void query.refetch()} /></Card>
    );
  } else if (empty) {
    body = <Card className="p-4"><p className="m-0 text-sm text-muted-foreground">{empty}</p></Card>;
  }
  return (
    <section aria-labelledby={id} className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id={id} className="tc-display m-0 text-[24px] leading-tight">{title}</h2>
        {link && (
          <Link href={link.href} className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
            {link.label}
          </Link>
        )}
      </div>
      {body}
    </section>
  );
}
