/**
 * The period's operating expense: `total_opex`, or the sum of the lines the stored report keeps instead (the page's twin
 * of `dashboard_contract.period_opex`). Null when there is no line, or one of them was not computed.
 */
import { isRecord, num } from "@/lib/wire";

export function periodOpex(pnl: unknown): number | null {
  if (!isRecord(pnl)) return null;
  const total = num(pnl.total_opex);
  if (total !== null) return total;
  const lines = isRecord(pnl.opex) ? Object.values(pnl.opex).map(num) : [];
  return lines.length > 0 && lines.every((v): v is number => v !== null) ? lines.reduce((a, b) => a + b, 0) : null;
}
