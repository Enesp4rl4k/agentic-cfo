/** The name to show for a company: an organisation saved with a blank name still loads, under a neutral label. */
export function orgDisplayName(name: string | null | undefined, untitled: string): string {
  const trimmed = (name ?? "").trim();
  return trimmed || untitled;
}
