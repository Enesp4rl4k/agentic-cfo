"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/hooks/useI18n";
import type { RadarWeek } from "@/lib/api/ledger";
import { cn } from "@/lib/utils";
import { buildCurve, CURVE_HEIGHT, CURVE_LEFT, CURVE_WIDTH, CURVE_WIDTH_NARROW, polyline } from "./curve";

type Copy = ReturnType<typeof useI18n>["t"]["cashRadar"];

/** True on a phone-width screen: the curve then draws in a narrower box so all 13 weeks fit without scrolling. */
function useNarrow(): boolean {
  const [narrow, setNarrow] = useState(false);
  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(max-width: 639px)");
    const apply = () => setNarrow(query.matches);
    apply();
    query.addEventListener("change", apply);
    return () => query.removeEventListener("change", apply);
  }, []);
  return narrow;
}

/**
 * The cash curve of the route: one closing value per week, the zero line, the
 * part below it tinted, the lowest week marked, the chosen week banded. The svg
 * is a picture for the eye; the table beside it is the keyboard and screen-reader
 * way to the same weeks, so the dots here are pointer-only.
 */
export function RadarCurve({
  weeks,
  known,
  selected,
  onSelect,
  copy,
  fmt,
  locale,
}: {
  weeks: RadarWeek[];
  known: boolean;
  selected: number | null;
  onSelect: (week: number) => void;
  copy: Copy;
  fmt: (value: number) => string;
  locale: string;
}) {
  const width = useNarrow() ? CURVE_WIDTH_NARROW : CURVE_WIDTH;
  const geo = buildCurve(weeks.map((w) => w.end_balance_cents), width);
  // Axis numbers in the plain form used elsewhere in the product ("500.000"), never "500 B" / "1 Mn".
  const plain = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 });
  const low = geo.points[geo.lowIndex];
  const lowWeek = weeks[geo.lowIndex];
  const goesNegative = low !== undefined && low.value < 0;
  const aria = goesNegative
    ? copy.curveAria.replace("{week}", String(lowWeek.week)).replace("{amount}", fmt(low.value / 100))
    : copy.curveAriaFlat;
  const step = weeks.length > 1 ? width / (weeks.length - 1) : width;
  const labelEvery = weeks.length > 9 ? 2 : 1;
  // The line is drawn as if every received cheque is collected: from the first such week on it is dashed and said so.
  const chequeAt = weeks.findIndex((w) => w.cheque_inflow_cents > 0);
  const dashed = known && chequeAt >= 0 ? chequeAt : -1;

  return (
    <figure className="m-0 space-y-3">
      <figcaption className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px] text-muted-foreground">
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-[3px] w-[22px] bg-foreground" aria-hidden="true" />
          {known ? copy.curveUnit : copy.curveMovementUnit}
        </span>
        {dashed >= 0 && (
          <span className="inline-flex items-center gap-2" data-testid="curve-cheque-legend">
            <span className="inline-block w-[22px] border-t-[3px] border-dashed border-foreground" aria-hidden="true" />
            {copy.curveCheque}
          </span>
        )}
        <span className="ml-auto inline-flex items-center gap-2">
          <span
            className="inline-block h-2.5 w-2.5 rounded-sm"
            style={{ background: "var(--tc-zone)", outline: "1px solid var(--destructive)" }}
            aria-hidden="true"
          />
          {copy.curveZero}
        </span>
      </figcaption>
      <svg
        viewBox={`${-CURVE_LEFT} 0 ${width + CURVE_LEFT + 16} ${CURVE_HEIGHT + 26}`}
        className="block h-auto w-full"
        data-testid="radar-curve"
        role="img"
        aria-label={aria}
      >
        {geo.negativeHeight > 0 && (
          <rect x={0} y={geo.zeroY} width={width} height={geo.negativeHeight} fill="var(--tc-zone)" />
        )}
        <g stroke="var(--border)" strokeWidth={1}>
          {geo.ticks
            .filter((t) => t.value !== 0)
            .map((t) => (
              <line key={t.value} x1={0} y1={t.y} x2={width} y2={t.y} />
            ))}
        </g>
        <line x1={0} y1={geo.zeroY} x2={width} y2={geo.zeroY} stroke="var(--foreground)" strokeWidth={1.5} />
        <g className="tc-mono" fontSize={14} fill="var(--muted-foreground)" textAnchor="end" data-testid="curve-axis">
          {geo.ticks.map((t) => (
            <text key={t.value} x={-8} y={t.y + 5}>
              {plain.format(t.value / 100).replace("-", "−")}
            </text>
          ))}
        </g>
        {weeks.map((w, i) =>
          w.week === selected ? (
            <rect
              key={w.week}
              x={geo.points[i].x - step / 2}
              y={0}
              width={step}
              height={CURVE_HEIGHT - 8}
              fill="var(--tc-ember)"
              opacity={0.1}
            />
          ) : null,
        )}
        <polyline
          points={polyline(dashed >= 0 ? geo.points.slice(0, dashed) : geo.points)}
          fill="none"
          stroke="var(--foreground)"
          strokeWidth={3}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {dashed >= 0 && (
          <polyline
            points={polyline(geo.points.slice(Math.max(0, dashed - 1)))}
            fill="none"
            stroke="var(--foreground)"
            strokeWidth={3}
            strokeDasharray="9 7"
            strokeLinejoin="round"
            data-testid="curve-cheque-dashed"
          />
        )}
        {geo.points.map((p, i) => {
          const week = weeks[i];
          const isLow = goesNegative && i === geo.lowIndex;
          const isSelected = week.week === selected;
          return (
            <g key={week.week} onClick={() => onSelect(week.week)} className="cursor-pointer">
              <circle cx={p.x} cy={p.y} r={Math.min(18, step / 2)} fill="transparent" />
              <circle
                cx={p.x}
                cy={p.y}
                r={isLow || isSelected ? 8 : 4.5}
                fill={isSelected ? "var(--tc-ember)" : isLow ? "var(--foreground)" : "var(--background)"}
                stroke="var(--foreground)"
                strokeWidth={isLow || isSelected ? 0 : 2}
              />
            </g>
          );
        })}
        <g className="tc-mono" fontSize={13} fill="var(--muted-foreground)" textAnchor="middle">
          {geo.points.map((p, i) =>
            i % labelEvery === 0 ? (
              <text key={weeks[i].week} x={p.x} y={CURVE_HEIGHT + 18} className={cn(weeks[i].week === selected && "font-semibold")}>
                {weeks[i].week}
              </text>
            ) : null,
          )}
        </g>
      </svg>
    </figure>
  );
}
