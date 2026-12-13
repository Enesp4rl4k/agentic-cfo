/** One plain line for a section the analysis did not compute: the reason the backend wrote, else the app's own wording. */
export function NotComputedNote({ reason, fallback }: { reason?: string | null; fallback: string }) {
  return (
    <p
      role="note"
      data-testid="section-not-computed"
      className="rounded-lg border border-dashed border-border bg-muted/30 px-4 py-3 text-sm text-muted-foreground"
    >
      {reason || fallback}
    </p>
  );
}
