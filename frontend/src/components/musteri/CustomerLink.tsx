"use client";

import { createContext, useContext, type ReactNode } from "react";
import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";
import { fill } from "@/components/musteri/format";

const PlainNames = createContext(false);

/** Inside this, customer names are text, not links: a printed sheet and its preview have nothing to click. */
export function PlainCustomerNames({ children }: Readonly<{ children: ReactNode }>) {
  return <PlainNames.Provider value>{children}</PlainNames.Provider>;
}

/** The customer's name as a link to their card. `itemId` is any open item id of the customer; the card finds the rest. */
export function CustomerLink({ itemId, name }: Readonly<{ itemId: string; name: string }>) {
  const { t } = useI18n();
  const plain = useContext(PlainNames);
  if (plain) return <>{name}</>;
  return (
    <Link href={`/musteriler/${encodeURIComponent(itemId)}`} title={fill(t.customers.linkTitle, { name })} className="text-primary underline-offset-2 hover:underline max-md:inline-block max-md:py-3">
      {name}
    </Link>
  );
}
