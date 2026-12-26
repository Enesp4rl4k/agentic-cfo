/**
 * The CTO score as a technology risk from 0 (healthiest) to 1 (worst), or null: the page's twin of
 * `backend/app/services/tech_risk.py`. The CTO pipeline scores 0-10 and counts problems. A record that does not say
 * which scale it is on is unknown; the scale is never guessed from the size of the number.
 */
import { isRecord, num } from "@/lib/wire";

export function techRisk(summary: unknown): number | null {
  if (!isRecord(summary)) return null;
  if (summary.score_scale !== "risk_0_10" && !("component_scores" in summary)) return null;
  const score = num(summary.overall_health_score);
  return score === null ? null : Math.max(0, Math.min(1, score / 10));
}
