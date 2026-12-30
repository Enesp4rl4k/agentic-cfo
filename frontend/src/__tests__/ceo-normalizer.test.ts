import { describe, it, expect } from "vitest";
import { normalizeCEOResult, type CEOView } from "@/lib/ceo-result";

describe("normalizeCEOResult", () => {
  it("maps the CEO orchestrator wire shape (title-bearing cross_risks, list domains)", () => {
    const view = normalizeCEOResult({
      job_id: "j-1",
      cross_risks: [
        {
          risk_id: "R-1",
          title: "Nakit açığı tech roadmap'ini kilitleyebilir",
          severity: "high",
          domains: ["finance", "tech"],
          recommended_action: "13. hafta planını dondur",
        },
      ],
      swot: {
        strengths: ["Nakit disiplini"],
        weaknesses: ["Tek müşteri bağımlılığı"],
        opportunities: [],
        threats: ["Kur oynaklığı"],
        strategic_priorities: ["Gelir çeşitlendirmesi"],
      },
      board_deck: {
        slides: [
          { slide_number: 1, title: "Yönetici Özeti", narrative: "Q1", key_metrics: [{ label: "Gelir", value: "₺1" }] },
          { slide_number: 2, title: "", narrative: "başlıksız — düşer" },
        ],
      },
      okr_status: {
        company_weighted_okr_score: 0.81,
        objectives: [
          {
            id: "o1",
            title: "Nakit dönüşümü",
            weight: 0.4,
            score: 0.7,
            momentum_label: "accelerating",
            key_results: [
              { kr: "DSO < 45", actual: 50, progress_pct: 60 },
              { kr: "Nakit pisti", actual: null, progress_pct: 0 },
            ],
          },
          { title: "", weight: "garbage" },
        ],
      },
      outlook: { base_case: [1, 2, "3"], optimistic: ["x", 4], pessimistic: null },
      financial_summary: { revenue_cents: 100, net_margin: "0.12", junk: "not-a-number" },
      strategic_priorities: [{ title: "Fiyatlandırma", rationale: "Marj", horizon: "Q2", owner: "CEO", metric: "%", target_date: "2026-06" }],
      decision_brief: { id: "db-1" },
      error: null,
    });

    expect(view).not.toBeNull();
    const v = view as CEOView;
    // cross_risks: title → description, domains[0] → domain (honest alias)
    expect(v.cross_risks).toHaveLength(1);
    expect(v.cross_risks[0].description).toBe("Nakit açığı tech roadmap'ini kilitleyebilir");
    expect(v.cross_risks[0].domain).toBe("finance");
    expect(v.cross_risks[0].risk_type).toBe("R-1");
    expect(v.cross_risks[0].severity).toBe("high");
    // swot
    expect(v.swot?.strengths).toEqual(["Nakit disiplini"]);
    expect(v.swot?.strategic_priorities).toEqual(["Gelir çeşitlendirmesi"]);
    // board deck: empty title dropped
    expect(v.board_deck).toHaveLength(1);
    expect(v.board_deck[0].content).toBe("Q1");
    expect(v.board_deck[0].highlights).toEqual([{ label: "Gelir", value: "₺1" }]);
    // okr: garbage row dropped, momentum fallback
    expect(v.okr_status?.company_score).toBe(0.81);
    expect(v.okr_status?.objectives).toHaveLength(1);
    expect(v.okr_status?.objectives[0].momentum).toBe("up");
    // progress_pct is 0–100; an unmeasured key result is named, not listed at 0%.
    expect(v.okr_status?.objectives[0].key_results).toEqual([{ name: "DSO < 45", progress: 0.6 }]);
    expect(v.okr_status?.unmeasured).toEqual(["Nakit pisti"]);
    // outlook: non-numeric entries dropped, series kept
    expect(v.outlook).toEqual({ base_case: [1, 2, 3], optimistic: [4], pessimistic: [] });
    // financial_summary: numbers only
    expect(v.financial_summary).toEqual({ revenue_cents: 100, net_margin: 0.12 });
    expect(v.strategic_priorities[0].title).toBe("Fiyatlandırma");
    expect(v.decision_brief).not.toBeNull();
  });

  it("keeps unmeasured objectives out of the scored ones and names them", () => {
    const objective = (title: string, score: number | null, actual: number | null) => ({
      id: title, title, weight: 0.2, score,
      key_results: [{ kr: `kr ${title}`, actual, progress_pct: score === null ? null : score * 100 }],
    });
    const v = normalizeCEOResult({
      okr_status: { company_weighted_okr_score: 0.8, objectives: [objective("a", 0.8, 1), objective("b", null, null)] },
    });
    expect(v?.okr_status?.company_score).toBe(0.8);
    expect(v?.okr_status?.objectives.map((o) => o.name)).toEqual(["a"]);
    expect(v?.okr_status?.unmeasured_objectives).toEqual(["b"]);
    expect(v?.okr_status?.unmeasured).toEqual(["kr b"]);
  });

  it.each([
    ["null", null],
    ["the 0 older saved results carry", 0],
  ])("has no company score when nothing was measured (%s)", (_name, saved) => {
    const v = normalizeCEOResult({
      okr_status: {
        company_weighted_okr_score: saved,
        objectives: [{ title: "a", weight: 0.2, score: saved, key_results: [{ kr: "k", actual: null, progress_pct: saved }] }],
      },
    });
    expect(v?.okr_status).toEqual({
      company_score: null, objectives: [], unmeasured_objectives: ["a"], unmeasured: ["k"],
    });
  });

  it("keeps a measured zero as a zero", () => {
    const v = normalizeCEOResult({
      okr_status: {
        company_weighted_okr_score: 0,
        objectives: [{ title: "a", weight: 0.2, score: 0, key_results: [{ kr: "k", actual: 0, progress_pct: 0 }] }],
      },
    });
    expect(v?.okr_status?.company_score).toBe(0);
    expect(v?.okr_status?.objectives[0].score).toBe(0);
  });

  it("returns null for non-objects and for payloads without any visible section", () => {
    expect(normalizeCEOResult(null)).toBeNull();
    expect(normalizeCEOResult("boom")).toBeNull();
    expect(normalizeCEOResult([])).toBeNull();
    expect(normalizeCEOResult({ job_id: "j", board_deck: "not-a-list" })).toBeNull();
  });

  it("keeps an error-only payload so the view can say so", () => {
    const v = normalizeCEOResult({ error: "CEO orchestrator timeout" });
    expect(v?.error).toBe("CEO orchestrator timeout");
    expect(v?.board_deck).toEqual([]);
    expect(v?.cross_risks).toEqual([]);
  });

  it("drops cross-risks with neither title, description nor action", () => {
    const v = normalizeCEOResult({ cross_risks: [{ severity: "high", domains: [] }] });
    expect(v).toBeNull();
  });

  it("rejects summary-with-garbage honesty (NaN company_score → null okr_status)", () => {
    const v = normalizeCEOResult({ okr_status: { company_weighted_okr_score: "n/a", objectives: [] } });
    expect(v).toBeNull();
  });

  it("keeps the reason an analysis was not saved, and only a known one", () => {
    const deck = { slides: [{ slide_number: 1, title: "Özet", narrative: "Metin" }] };
    expect(normalizeCEOResult({ board_deck: deck, not_stored_reason: "read_only" })!.not_stored_reason).toBe("read_only");
    expect(normalizeCEOResult({ board_deck: deck, not_stored_reason: "other" })!.not_stored_reason).toBeNull();
    expect(normalizeCEOResult({ board_deck: deck })!.not_stored_reason).toBeNull();
  });
});
