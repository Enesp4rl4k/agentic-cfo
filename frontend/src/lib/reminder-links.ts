/**
 * The two links a reminder draft offers. They are plain links the person clicks: this app sends nothing.
 * A recipient is put in only when the customer's record holds one, and never guessed; today no record does.
 */

/** `mailto:` with the subject and the (possibly edited) text, percent-encoded. A recipient only when the record has one. */
export function mailtoLink(subject: string, body: string, email?: string | null): string {
  const to = email?.trim() ? encodeURIComponent(email.trim()) : "";
  return `mailto:${to}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}

/** `https://wa.me/?text=` with the text. A number is put in only when the record has one, as digits (no plus, no spaces). */
export function whatsappLink(text: string, phone?: string | null): string {
  const digits = (phone ?? "").replace(/\D/g, "");
  return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`;
}
