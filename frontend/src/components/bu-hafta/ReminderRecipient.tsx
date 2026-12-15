"use client";

import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";
import type { ReminderContact } from "@/lib/api/reminder-drafts";

/**
 * Who the links of a draft are addressed to, and where that comes from: only what the owner typed on the customer
 * card, said as such. With nothing on the card the links open empty, as before, and the owner is pointed at the card.
 */
export function ReminderRecipient({ contact, itemId }: Readonly<{ contact: ReminderContact; itemId: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const held = Boolean(contact.email || contact.phone);
  return (
    <div className="space-y-0.5 rounded-md border border-border p-3 text-sm" data-testid="reminder-recipient">
      {contact.email && <p className="m-0 break-words">{copy.recipientMail.replace("{email}", contact.email)}</p>}
      {contact.phone && <p className="m-0 break-words">{copy.recipientWhatsapp.replace("{display}", contact.phone_display ?? `+${contact.phone}`)}</p>}
      {contact.contact_person && <p className="m-0 break-words">{copy.recipientPerson.replace("{name}", contact.contact_person)}</p>}
      {!held && <p className="m-0 text-muted-foreground">{copy.recipientNone}</p>}
      <Link href={`/musteriler/${encodeURIComponent(itemId)}`} className="inline-flex min-h-[44px] items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
        {contact.from_card ? copy.recipientEdit : copy.recipientAdd}
      </Link>
    </div>
  );
}
