/**
 * The people score as a health from 0 (worst) to 10 (healthiest), or null: the page's twin of
 * `backend/app/services/hr_health.py`. The field was stored as a risk until 2026-10-10. A record that carries neither
 * the scale nor `headcount.total_fte`, which arrived in the same change, may be either and has no score.
 */
import { isRecord, num } from "@/lib/wire";

export function hrHealth(chro: unknown): number | null {
  if (!isRecord(chro) || !isRecord(chro.chro_summary)) return null;
  const { score_scale, chro_health_score } = chro.chro_summary;
  const known = score_scale !== undefined
    ? score_scale === "health_0_10"
    : isRecord(chro.headcount) && num(chro.headcount.total_fte) !== null;
  return known ? num(chro_health_score) : null;
}
