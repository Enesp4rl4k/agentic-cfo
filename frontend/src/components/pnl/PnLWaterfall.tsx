"use client";

import { BarChart, Bar, Cell, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import { useI18n } from "@/hooks/useI18n";
import { useCurrencyFormat, useCurrencySymbol } from "@/hooks/useCurrencyFormat";
import { isKnown } from "@/lib/missing";
import { CategoryTick } from "@/components/pnl/CategoryTick";
import { axisStyle, titleCaseKey, tooltipStyle } from "@/components/pnl/chart-style";
import type { PnLData } from "@/types";

// Built with Recharts stacked bars: invisible "base" bar + colored "value" bar
export function WaterfallChart({ pnl }: { pnl: PnLData }) {
  const fmt = useCurrencyFormat();
  const symbol = useCurrencySymbol();
  const { t } = useI18n();
  const { waterfall, opex } = t.pnl;

  const { revenue, cogs, net_income: netIncome } = pnl;
  // A figure that was not computed has no bar: the page says so once, above, instead of drawing zeros.
  if (!isKnown(revenue) || !isKnown(cogs) || !isKnown(netIncome)) return null;

  const opexEntries = Object.entries(pnl.opex).filter(([, v]) => v != null && v !== 0);

  // Build waterfall steps
  const steps: { name: string; base: number; value: number; color: string }[] = [];

  let running = 0;

  // Revenue bar (start)
  steps.push({
    name: waterfall.revenue,
    base: 0,
    value: revenue,
    color: "var(--success)",
  });
  running = revenue;

  // COGS (negative)
  if (cogs > 0) {
    steps.push({
      name: waterfall.cogs,
      base: revenue - cogs,
      value: cogs,
      color: "color-mix(in srgb, var(--destructive) 70%, transparent)",
    });
    running = revenue - cogs;
  }

  // OpEx items
  opexEntries.forEach(([key, val]) => {
    const v = val ?? 0;
    running -= v;
    steps.push({
      name: opex.labels[key] ?? titleCaseKey(key),
      base: running,
      value: v,
      color: "rgb(var(--c-blue-500) / 0.7)",
    });
  });

  // Net income (final)
  steps.push({
    name: waterfall.netIncome,
    base: 0,
    value: netIncome,
    color: netIncome >= 0 ? "var(--success)" : "var(--destructive)",
  });

  const fmtK = (v: number) =>
    `${v < 0 ? "-" : ""}${symbol}${Math.abs(v) >= 1000 ? `${(Math.abs(v) / 1000).toFixed(0)}k` : Math.round(Math.abs(v))}`;

  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <h2 className="mb-0.5 text-sm font-medium">{waterfall.heading}</h2>
      <p className="mb-4 text-xs text-muted-foreground">
        {waterfall.flow}
      </p>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={steps} margin={{ top: 4, right: 4, left: -4, bottom: 40 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
          <XAxis
            dataKey="name"
            {...axisStyle}
            tick={<CategoryTick />}
            interval={0}
          />
          <YAxis {...axisStyle} tickFormatter={fmtK} />
          <Tooltip
            {...tooltipStyle}
            formatter={(v: number, name: string) =>
              name === "value" ? [fmt(v), waterfall.amount] : null
            }
          />
          {/* Invisible base (spacer) */}
          <Bar dataKey="base" stackId="wf" fill="transparent" />
          {/* Visible bar */}
          <Bar dataKey="value" stackId="wf" radius={[3, 3, 0, 0]}>
            {steps.map((s, i) => (
              <Cell key={i} fill={s.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

