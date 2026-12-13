/**
 * A narrative the backend wrote (a template or a language model) shown as text.
 *
 * The backend already writes it as plain Turkish (`app/core/narrative_text.py`). Results stored before that still
 * carry markdown marks, `[CRITICAL]` tags and English number shapes, so the page runs the same deterministic
 * clean-up on what it reads: nothing in the words changes, only how they are written.
 */

const SEVERITY: Record<string, { tr: string; en: string }> = {
  critical: { tr: "Kritik", en: "Critical" },
  high: { tr: "Yüksek", en: "High" },
  medium: { tr: "Orta", en: "Medium" },
  low: { tr: "Düşük", en: "Low" },
  warning: { tr: "Uyarı", en: "Warning" },
  info: { tr: "Bilgi", en: "Info" },
};

const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const ISO_MONTH = /(?<![\d-])(\d{4})-(0[1-9]|1[0-2])(?![\d-])/g;
const EN_THOUSANDS = /(?<![\d.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d,])/g;
const EN_DECIMAL = /(?<![\d.,])(\d+)\.(\d{1,2})(?![\d.,])/g;

function swapSeparators(s: string): string {
  return s.replace(/[.,]/g, (c) => (c === "." ? "," : "."));
}

/** The narrative as plain text; line breaks are kept. `locale` is the app locale ("tr" | "en"). */
export function plainNarrative(text: string | null | undefined, locale: string): string {
  if (!text) return "";
  const tr = locale === "tr";
  let out = text
    .replace(/\*\*([\s\S]+?)\*\*/g, "$1")
    .replace(/(?<![\w*])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![\w*])/g, "$1")
    .replace(/^[ \t]*#{1,6}[ \t]+/gm, "")
    .replace(/\[\s*(critical|high|medium|low|warning|info)\s*\]/gi, (_m, sev: string) => {
      const label = SEVERITY[sev.toLowerCase()];
      return `${tr ? label.tr : label.en}:`;
    });
  if (tr) {
    out = out
      .replace(ISO_MONTH, (_m, y: string, mo: string) => `${AYLAR[Number(mo) - 1]} ${y}`)
      .replace(EN_THOUSANDS, swapSeparators)
      .replace(EN_DECIMAL, (_m, whole: string, frac: string) => `${whole},${frac}`);
  }
  return out;
}
