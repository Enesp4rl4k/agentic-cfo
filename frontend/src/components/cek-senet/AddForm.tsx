"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useI18n } from "@/hooks/useI18n";
import { CEK_KEY } from "@/hooks/useCekSenet";
import { invalidateLedgerReaders } from "@/hooks/useLedgerRefresh";
import { addCekSenet, type Direction, type Instrument } from "@/lib/api/cek-senet";
import { parseAmountToCents } from "@/lib/cek-senet";

const CURRENCIES = ["TRY", "USD", "EUR", "GBP"] as const;
const button =
  "inline-flex min-h-[44px] items-center rounded-md border border-border bg-background px-4 text-sm font-medium hover:bg-accent disabled:opacity-50";
const field = "min-h-[44px] rounded-md border border-border bg-background px-3 text-sm text-foreground";
const label = "flex min-w-0 flex-col gap-1 text-xs text-muted-foreground";

/**
 * Entering a cheque or note. Type, direction and currency start empty: none is guessed. What is saved is the
 * owner's statement, and the form says so.
 */
export function AddForm() {
  const { t } = useI18n();
  const copy = t.cekSenet;
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState("");
  const [direction, setDirection] = useState("");
  const [counterparty, setCounterparty] = useState("");
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState("");
  const [due, setDue] = useState("");
  const [bank, setBank] = useState("");
  const [number, setNumber] = useState("");
  const [note, setNote] = useState("");
  const [amountBad, setAmountBad] = useState(false);

  const save = useMutation({
    mutationFn: () => {
      const cents = parseAmountToCents(amount) as number;
      return addCekSenet({
        instrument: kind as Instrument, direction: direction as Direction, counterparty: counterparty.trim(),
        amount_cents: cents, currency, due_date: due,
        bank: bank.trim() || null, number: number.trim() || null, note: note.trim() || null,
      });
    },
    onSuccess: async () => {
      await Promise.all([client.invalidateQueries({ queryKey: CEK_KEY }), invalidateLedgerReaders(client)]);
      setOpen(false);
      setKind(""); setDirection(""); setCounterparty(""); setAmount(""); setCurrency(""); setDue(""); setBank(""); setNumber(""); setNote("");
    },
  });

  if (!open) {
    return <button type="button" className={`${button} print:hidden`} onClick={() => setOpen(true)}>{copy.add}</button>;
  }
  return (
    <form
      className="grid gap-3 rounded-md border border-border p-4 sm:grid-cols-2"
      aria-label={copy.add}
      onSubmit={(e) => {
        e.preventDefault();
        const bad = parseAmountToCents(amount) === null;
        setAmountBad(bad);
        if (!bad) save.mutate();
      }}
    >
      <label className={label}>
        {copy.fType}
        <select required value={kind} onChange={(e) => setKind(e.target.value)} className={field}>
          <option value="">{copy.choose}</option>
          <option value="cheque">{copy.kindCheque}</option>
          <option value="promissory_note">{copy.kindNote}</option>
        </select>
      </label>
      <label className={label}>
        {copy.fDirection}
        <select required value={direction} onChange={(e) => setDirection(e.target.value)} className={field}>
          <option value="">{copy.choose}</option>
          <option value="payable">{copy.dirPayable}</option>
          <option value="receivable">{copy.dirReceivable}</option>
        </select>
      </label>
      <label className={`${label} sm:col-span-2`}>
        {copy.fCounterparty}
        <input type="text" required maxLength={300} value={counterparty} onChange={(e) => setCounterparty(e.target.value)} className={field} />
      </label>
      <label className={label}>
        {copy.fAmount}
        <input type="text" inputMode="decimal" required value={amount} onChange={(e) => setAmount(e.target.value)} aria-invalid={amountBad} className={field} />
        <span>{amountBad ? copy.amountInvalid : copy.amountHint}</span>
      </label>
      <label className={label}>
        {copy.fCurrency}
        <select required value={currency} onChange={(e) => setCurrency(e.target.value)} className={field}>
          <option value="">{copy.choose}</option>
          {CURRENCIES.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </label>
      <label className={label}>
        {copy.fDue}
        <input type="date" required value={due} onChange={(e) => setDue(e.target.value)} className={field} />
      </label>
      <label className={label}>
        {copy.fBank}
        <input type="text" maxLength={200} value={bank} onChange={(e) => setBank(e.target.value)} className={field} />
      </label>
      <label className={label}>
        {copy.fNumber}
        <input type="text" maxLength={200} value={number} onChange={(e) => setNumber(e.target.value)} className={field} />
      </label>
      <label className={label}>
        {copy.fNote}
        <input type="text" maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} className={field} />
      </label>
      <p className="m-0 text-xs text-muted-foreground sm:col-span-2">{copy.formStatement}</p>
      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <button type="submit" className={button} disabled={save.isPending}>{save.isPending ? copy.saving : copy.save}</button>
        <button type="button" className={button} disabled={save.isPending} onClick={() => setOpen(false)}>{copy.dismiss}</button>
      </div>
      {save.isError && <p role="alert" className="m-0 text-xs text-destructive sm:col-span-2">{copy.saveFailed}</p>}
    </form>
  );
}
