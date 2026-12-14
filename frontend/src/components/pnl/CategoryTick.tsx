/** Longest category label drawn on an axis, in characters; the rest is cut with an ellipsis and read in full from the tooltip. */
export const CATEGORY_TICK_MAX = 16;

export function shortCategory(label: string, max = CATEGORY_TICK_MAX): string {
  const chars = Array.from(label);
  return chars.length > max ? `${chars.slice(0, max - 1).join("").trimEnd()}…` : label;
}

/**
 * A slanted x-axis label that cannot run past the chart's left edge: a long name ("Satılan malın maliyeti (COGS)") is
 * cut to `CATEGORY_TICK_MAX` characters and carries its full text as the hover title (and as an accessible name).
 */
export function CategoryTick({
  x = 0, y = 0, payload,
}: Readonly<{ x?: number; y?: number; payload?: { value?: string | number } }>) {
  const full = String(payload?.value ?? "");
  return (
    <g transform={`translate(${x},${y})`}>
      <title>{full}</title>
      <text
        x={0}
        y={0}
        dy={10}
        textAnchor="end"
        fontSize={11}
        fill="var(--muted-foreground)"
        transform="rotate(-35)"
        aria-label={full}
      >
        {shortCategory(full)}
      </text>
    </g>
  );
}
