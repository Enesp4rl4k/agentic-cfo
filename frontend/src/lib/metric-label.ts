/**
 * Plain-language name for a technical metric id (e.g. "finance.runway_months").
 * Unknown ids return null: the customer never sees a raw id.
 */
export function metricChipLabel(labels: Record<string, string>, metricId: string): string | null {
  return Object.prototype.hasOwnProperty.call(labels, metricId) ? labels[metricId] : null;
}
