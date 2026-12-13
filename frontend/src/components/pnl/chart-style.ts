/** Recharts tooltip and axis styling shared by the P&L charts. */
export const tooltipStyle = {
  contentStyle: {
    background: "var(--card)",
    border: "1px solid var(--border)",
    borderRadius: "6px",
    fontSize: "12px",
    color: "var(--foreground)",
    padding: "8px 12px",
  },
  cursor: { fill: "color-mix(in srgb, var(--border) 40%, transparent)" },
};

export const axisStyle = {
  tick: { fontSize: 11, fill: "var(--muted-foreground)" },
  axisLine: { stroke: "var(--border)" },
  tickLine: false as const,
};

/** Backend opex key ("other_expense") -> human label when no translation exists. */
export function titleCaseKey(key: string): string {
  return key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
