/**
 * The link for the operator's support contact (SUPPORT_CONTACT): an e-mail address becomes a mailto link, a phone number
 * a tel link, a web address stays as it is. Anything else has no link and is shown as plain text; nothing is invented.
 */
export function contactHref(contact: string | null | undefined): string | null {
  const value = contact?.trim();
  if (!value) return null;
  if (/^(https?:\/\/|mailto:|tel:)/i.test(value)) return value;
  if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) return `mailto:${value}`;
  if (/^\+?[\d\s()-]{7,}$/.test(value)) return `tel:${value.replace(/[\s()-]/g, "")}`;
  return null;
}
