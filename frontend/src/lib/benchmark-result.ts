/**
 * `GET /benchmark/{job_id}` as the server writes it (`BenchmarkEngine.build_full_comparison`,
 * backend/app/services/benchmark.py): `{sector, verified, metrics: {<key>: {benchmark, company_value,
 * percentile_position, ...}}, overall_label?}`. It states no company name or size, no strengths or
 * weaknesses and no numeric percentile (only the quartile), so none of those is made up here.
 */
import type { MessageTree } from "@/lib/i18n";
import { isRecord, num, strOrNull } from "@/lib/wire";

export type QuartilePosition = "bottom_25" | "p25_p50" | "p50_p75" | "top_25";

export interface BenchmarkMetricView {
  metric: string;
  company_value: number | null;
  benchmark_p25: number | null;
  benchmark_p50: number | null;
  benchmark_p75: number | null;
  percentile: number | null;
  position: QuartilePosition | null;
  unit: string;
  verdict: string;
  higher_is_better: boolean;
}

export interface BenchmarkView {
  company_name: string | null;
  sector: string;
  company_size: string | null;
  items: BenchmarkMetricView[];
  summary: string | null;
  strengths: string[];
  weaknesses: string[];
}

const POSITIONS: readonly string[] = ["bottom_25", "p25_p50", "p50_p75", "top_25"];

export function normalizeBenchmark(
  raw: unknown,
  text: MessageTree["analytics"]["benchmark"],
): BenchmarkView | null {
  if (!isRecord(raw) || !isRecord(raw.metrics)) return null;
  const names: Record<string, string> = text.metricNames;
  const items = Object.entries(raw.metrics).map(([key, value]): BenchmarkMetricView => {
    const entry = isRecord(value) ? value : {};
    const bands = isRecord(entry.benchmark) ? entry.benchmark : {};
    const position = POSITIONS.includes(entry.percentile_position as string)
      ? (entry.percentile_position as QuartilePosition)
      : null;
    return {
      metric: names[key] ?? key,
      company_value: num(entry.company_value),
      benchmark_p25: num(bands.p25),
      benchmark_p50: num(bands.p50),
      benchmark_p75: num(bands.p75),
      percentile: null,
      position,
      unit: "%", // all four compared metrics are ratios
      verdict: position ? text.positions[position] : text.noData,
      higher_is_better: key !== "opex_to_revenue",
    };
  });
  return {
    company_name: null,
    sector: strOrNull(raw.sector) ?? "—",
    company_size: null,
    items,
    summary: strOrNull(raw.overall_label),
    strengths: [],
    weaknesses: [],
  };
}
