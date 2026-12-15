"use client";

import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";
import { fill } from "@/components/musteri/format";

/** The customer's name as a link to their card. `itemId` is any open item id of the customer; the card finds the rest. */
export function CustomerLink({ itemId, name }: Readonly<{ itemId: string; name: string }>) {
  const { t } = useI18n();
  return (
    <Link href={`/musteriler/${encodeURIComponent(itemId)}`} title={fill(t.customers.linkTitle, { name })} className="text-primary underline-offset-2 hover:underline">
      {name}
    </Link>
  );
}
