"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useI18n } from "@/hooks/useI18n";
import { CardSection, EmptyLine } from "@/components/musteri/CardParts";
import { fill } from "@/components/musteri/format";
import { deleteCustomerContact, saveCustomerContact, type ContactInput, type ContactView, type CustomerCard } from "@/lib/api/customers";
import { formatDateTime } from "@/lib/format-date";

/** Every card and the list are read again after a change: a card may be open under an item id or under its key. */
export const CARD_KEY = ["customer-card"];
export const LIST_KEY = ["customers"];
export const cardKey = (key: string) => [...CARD_KEY, key];

const buttonClass =
  "inline-flex min-h-[44px] items-center justify-center rounded-md border border-border bg-background px-4 text-sm font-medium hover:bg-accent disabled:opacity-50";
const fieldClass = "min-h-[44px] rounded-md border border-border bg-background px-3 text-sm text-foreground";

const empty: ContactInput = { email: "", phone: "", contact_person: "", note: "" };
const fromView = (c: ContactView): ContactInput => ({ email: c.email ?? "", phone: c.phone ? `+${c.phone}` : "", contact_person: c.contact_person ?? "", note: c.note ?? "" });

function Held({ contact, locale }: Readonly<{ contact: ContactView; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const rows: [string, string | null][] = [[copy.contactEmail, contact.email], [copy.contactPhone, contact.phone_display], [copy.contactPerson, contact.contact_person], [copy.contactNote, contact.note]];
  const when = contact.updated_at ? formatDateTime(contact.updated_at, locale) : "";
  return (
    <div className="space-y-1" data-testid="contact-held">
      <dl className="m-0 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-0.5 text-sm">
        {rows.filter(([, value]) => value).map(([label, value]) => (
          <div key={label} className="contents"><dt className="text-muted-foreground">{label}</dt><dd className="m-0 break-words">{value}</dd></div>
        ))}
      </dl>
      {contact.phone && <p className="m-0 text-xs text-muted-foreground" data-testid="contact-phone-used">{fill(copy.contactStoredPhone, { display: contact.phone_display ?? "", digits: contact.phone })}</p>}
      <p className="m-0 text-xs text-muted-foreground">
        {contact.updated_by ? fill(copy.contactChanged, { name: contact.updated_by, date: when }) : fill(copy.contactChangedUnknown, { date: when })}
      </p>
      {contact.other_rows > 0 && <p className="m-0 text-xs text-muted-foreground">{copy.contactOthers}</p>}
    </div>
  );
}

function Form({ cardId, initial, onDone }: Readonly<{ cardId: string; initial: ContactInput; onDone: () => void }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const client = useQueryClient();
  const [values, setValues] = useState<ContactInput>(initial);
  const save = useMutation({
    mutationFn: () => saveCustomerContact(cardId, values),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: CARD_KEY });
      await client.invalidateQueries({ queryKey: LIST_KEY });
      onDone();
    },
  });
  const set = (name: keyof ContactInput) => (e: { target: { value: string } }) => setValues({ ...values, [name]: e.target.value });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate();
  };
  return (
    <form onSubmit={submit} className="space-y-3" data-testid="contact-form">
      <label className="flex flex-col gap-1 text-xs text-muted-foreground">{copy.contactEmail}
        <input type="email" inputMode="email" autoComplete="off" maxLength={254} value={values.email} onChange={set("email")} className={fieldClass} />
      </label>
      <label className="flex flex-col gap-1 text-xs text-muted-foreground">{copy.contactPhone}
        <input type="tel" inputMode="tel" autoComplete="off" maxLength={40} value={values.phone} onChange={set("phone")} className={fieldClass} />
        <span>{copy.contactPhoneHint}</span>
      </label>
      <label className="flex flex-col gap-1 text-xs text-muted-foreground">{copy.contactPerson}
        <input type="text" autoComplete="off" maxLength={120} value={values.contact_person} onChange={set("contact_person")} className={fieldClass} />
      </label>
      <label className="flex flex-col gap-1 text-xs text-muted-foreground">{copy.contactNote}
        <textarea rows={2} maxLength={500} value={values.note} onChange={set("note")} className="rounded-md border border-border bg-background p-3 text-sm text-foreground" />
      </label>
      {save.isError && <p role="alert" className="m-0 text-sm text-destructive">{save.error instanceof Error && save.error.message ? save.error.message : copy.contactFailed}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" className={buttonClass} disabled={save.isPending}>{save.isPending ? copy.contactSaving : copy.contactSave}</button>
        <button type="button" className={buttonClass} onClick={onDone}>{copy.contactDeleteCancel}</button>
      </div>
    </form>
  );
}

function DeleteContact({ cardId }: Readonly<{ cardId: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const client = useQueryClient();
  const [asking, setAsking] = useState(false);
  const remove = useMutation({
    mutationFn: () => deleteCustomerContact(cardId),
    onSuccess: async () => {
      setAsking(false);
      await client.invalidateQueries({ queryKey: CARD_KEY });
      await client.invalidateQueries({ queryKey: LIST_KEY });
    },
  });
  if (!asking) return <button type="button" className={buttonClass} onClick={() => setAsking(true)}>{copy.contactDelete}</button>;
  return (
    <div role="alertdialog" aria-label={copy.contactDelete} className="space-y-2 rounded-md border border-border p-3">
      <p className="m-0 text-sm">{copy.contactDeleteAsk}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={buttonClass} disabled={remove.isPending} onClick={() => remove.mutate()}>{copy.contactDeleteConfirm}</button>
        <button type="button" className={buttonClass} onClick={() => setAsking(false)}>{copy.contactDeleteCancel}</button>
      </div>
      {remove.isError && <p role="alert" className="m-0 text-sm text-destructive">{copy.contactFailed}</p>}
    </div>
  );
}

/** "İletişim bilgileri": what the owner typed in, with who changed it and when; owner, admin and cfo edit it. */
export function ContactSection({ card, locale }: Readonly<{ card: CustomerCard; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const [editing, setEditing] = useState(false);
  const contact = card.contact;
  const form = <Form cardId={card.key} initial={contact.held ? fromView(contact) : empty} onDone={() => setEditing(false)} />;
  return (
    <CardSection title={copy.sectionContact} note={copy.contactIntro} testId="card-contact">
      {contact.held ? <Held contact={contact} locale={locale} /> : <EmptyLine>{copy.contactNone}</EmptyLine>}
      {editing && form}
      {!editing && card.can_edit && (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={buttonClass} onClick={() => setEditing(true)}>{contact.held ? copy.contactEdit : copy.contactAdd}</button>
          {contact.held && <DeleteContact cardId={card.key} />}
        </div>
      )}
      {!card.can_edit && <EmptyLine>{copy.contactReadOnly}</EmptyLine>}
      <p className="m-0 text-xs text-muted-foreground">{copy.contactPrivacy}</p>
    </CardSection>
  );
}
