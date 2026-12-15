"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useI18n } from "@/hooks/useI18n";
import { CardSection, EmptyLine } from "@/components/musteri/CardParts";
import { CARD_KEY, LIST_KEY } from "@/components/musteri/ContactSection";
import { fill } from "@/components/musteri/format";
import { linkCustomers, unlinkCustomers, type CustomerCard, type SimilarCustomer } from "@/lib/api/customers";
import { formatDate } from "@/lib/format-date";

const buttonClass =
  "inline-flex min-h-[44px] items-center justify-center rounded-md border border-border bg-background px-4 text-sm font-medium hover:bg-accent disabled:opacity-50";

function Candidate({ card, other, canEdit }: Readonly<{ card: CustomerCard; other: SimilarCustomer; canEdit: boolean }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const client = useQueryClient();
  const [asking, setAsking] = useState(false);
  const link = useMutation({
    mutationFn: () => linkCustomers(card.key, other.key),
    onSuccess: async () => {
      setAsking(false);
      await client.invalidateQueries({ queryKey: CARD_KEY });
      await client.invalidateQueries({ queryKey: LIST_KEY });
    },
  });
  return (
    <li className="space-y-1 border-t border-border py-2 first:border-t-0" data-testid="similar-row">
      <p className="m-0 break-words text-sm font-medium">{other.name}</p>
      <p className="m-0 break-words text-xs text-muted-foreground">{other.spellings.join(" / ")} · {fill(copy.openCount, { n: other.item_count })}</p>
      <div className="flex flex-wrap gap-2">
        <Link href={`/musteriler/${other.key}`} className={buttonClass} aria-label={fill(copy.similarOpen, { name: other.name })}>{copy.openCard}</Link>
        {canEdit && !asking && <button type="button" className={buttonClass} onClick={() => setAsking(true)}>{copy.similarMark}</button>}
      </div>
      {asking && (
        <div role="alertdialog" aria-label={copy.similarMark} className="space-y-2 rounded-md border border-border p-3">
          <p className="m-0 text-sm">{fill(copy.similarConfirm, { one: card.name, two: other.name })}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={buttonClass} disabled={link.isPending} onClick={() => link.mutate()}>{copy.similarConfirmYes}</button>
            <button type="button" className={buttonClass} onClick={() => setAsking(false)}>{copy.similarConfirmNo}</button>
          </div>
          {link.isError && <p role="alert" className="m-0 text-sm text-destructive">{link.error instanceof Error && link.error.message ? link.error.message : copy.similarFailed}</p>}
        </div>
      )}
    </li>
  );
}

function Combined({ card, locale }: Readonly<{ card: CustomerCard; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const client = useQueryClient();
  const unlink = useMutation({
    mutationFn: (id: string) => unlinkCustomers(id),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: CARD_KEY });
      await client.invalidateQueries({ queryKey: LIST_KEY });
    },
  });
  return (
    <div className="space-y-1" data-testid="links">
      <p className="m-0 text-xs font-medium text-muted-foreground">{copy.linksTitle}</p>
      <ul className="m-0 list-none p-0">
        {card.links.map((row) => (
          <li key={row.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-1 text-sm">
            <span className="min-w-0 break-words">
              {fill(copy.linkLine, { a: row.name_a ?? "", b: row.name_b ?? "", on: formatDate(row.on, locale) })}
              {row.by && <> · {fill(copy.linkBy, { name: row.by })}</>}
            </span>
            {card.can_edit && <button type="button" className={buttonClass} disabled={unlink.isPending} onClick={() => unlink.mutate(row.id)}>{copy.unlink}</button>}
          </li>
        ))}
      </ul>
      {unlink.isError && <p role="alert" className="m-0 text-sm text-destructive">{copy.unlinkFailed}</p>}
    </div>
  );
}

/** The spellings that make up this card, and the other records whose name only looks alike: the owner decides. */
export function SpellingsSection({ card, locale }: Readonly<{ card: CustomerCard; locale: string }>) {
  const { t } = useI18n();
  const copy = t.customers;
  const merged = card.spellings.length > 1;
  if (!merged && card.similar.length === 0 && card.links.length === 0) return null;
  return (
    <CardSection title={copy.sectionSpellings} note={merged ? copy.spellingsNote : undefined} testId="card-spellings">
      {merged && (
        <ul className="m-0 list-none p-0 text-sm" data-testid="spellings">
          {card.spellings.map((s) => <li key={s.name} className="break-words">{fill(copy.spellingCount, { name: s.name, n: s.count })}</li>)}
        </ul>
      )}
      {card.links.length > 0 && <Combined card={card} locale={locale} />}
      {card.similar.length > 0 && (
        <div className="space-y-1" data-testid="similar">
          <p className="m-0 text-sm font-medium">{fill(copy.similarLine, { names: card.similar.map((s) => s.name).join(", ") })}</p>
          <p className="m-0 text-xs text-muted-foreground">{copy.similarNote}</p>
          <ul className="m-0 list-none p-0">{card.similar.map((other) => <Candidate key={other.key} card={card} other={other} canEdit={card.can_edit} />)}</ul>
        </div>
      )}
      {!card.can_edit && card.similar.length > 0 && <EmptyLine>{copy.contactReadOnly}</EmptyLine>}
    </CardSection>
  );
}
