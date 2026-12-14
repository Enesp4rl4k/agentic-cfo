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

/**
 * One colour per expense category, shared by every chart that draws expenses (the P&L breakdown and the CFO view),
 * so a category has the same colour wherever it is drawn. Tokens and mid-lightness colours that hold in both themes.
 */
export const EXPENSE_COLORS: Record<string, string> = {
  cogs:          "color-mix(in srgb, var(--destructive) 70%, transparent)",
  salary:        "var(--tc-ember)",
  rent:          "oklch(0.65 0.18 295)",
  utilities:     "oklch(0.65 0.17 200)",
  marketing:     "oklch(0.65 0.20 330)",
  technology:    "rgb(var(--c-blue-500))",
  other_expense: "var(--muted-foreground)",
};

export const expenseColor = (key: string): string => EXPENSE_COLORS[key] ?? "var(--muted-foreground)";
