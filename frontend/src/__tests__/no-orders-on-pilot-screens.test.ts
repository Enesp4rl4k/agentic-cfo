/**
 * The weekly view ("Bu hafta") and the cash route ("Nakit rotası") are the pilot: their sentences state facts and never
 * give orders (pilot rehearsal 5: "Güncel ekstreyi yükleyin", "yanıtlayın", "en önemli tek eylemi"). A button or link
 * label ("Yeni ekstre yükle") is not a sentence; a sentence is a string with a full stop, a semicolon or a colon.
 */
import { describe, expect, it } from "vitest";
import { en } from "@/lib/i18n/messages/en";
import { tr } from "@/lib/i18n/messages/tr";

const NAMESPACES = ["cashRadar", "ledgerUpdate", "buHafta", "haftalikOzet", "unknowns", "promise", "degisim", "otherCurrency"] as const;

const TR_ORDER = /\b(yükleyin|yanıtlayın|cevaplayın|seçin|girin|onaylayın|belirleyin|kontrol edin|bakın|arayın|işaretleyin|ekleyin|çalıştırın|gönderin|bırakın|açın|deneyin|yenileyin|bekleyin|başlatın|güncelleyin|düzeltin|tamamlayın|değerlendirin|inceleyin|uzlaştırın|müzakere edin|yapın|verin|belirtin|söyleyin|yazın|tıklayın|kullanın|kaydedin|doğrulayın|paylaşın|teyit edin|hatırlatın|konuşun|erteleyin|öne çekin|görüşün|ödeyin|tahsil edin)\b/i;
const EN_ORDER = /(^|[.;:] )(Upload|Answer|Try|Select|Choose|Enter|Confirm|Run|Check|Call|Negotiate|Reconcile|Review|Reply|Fill|Click|Send|Add|Set|Write|Do not)\b/;

function sentences(tree: unknown, path: string, out: [string, string][]): [string, string][] {
  if (typeof tree === "string") {
    if (/[.;:]/.test(tree)) out.push([path, tree]);
  } else if (tree && typeof tree === "object") {
    for (const [k, v] of Object.entries(tree)) sentences(v, `${path}.${k}`, out);
  }
  return out;
}

describe("no order-like sentence on the pilot screens", () => {
  for (const [name, tree, order] of [["tr", tr, TR_ORDER], ["en", en, EN_ORDER]] as const) {
    it(`${name}: weekly view and cash route sentences give no orders`, () => {
      const found = NAMESPACES.flatMap((ns) => sentences((tree as Record<string, unknown>)[ns], ns, []))
        .filter(([, text]) => order.test(text) || /tek eylem|single most important action/i.test(text))
        .map(([path, text]) => `${path}: ${text}`);
      expect(found).toEqual([]);
    });
  }

  it("the check sees an order and lets a fact through", () => {
    expect(TR_ORDER.test("Güncel ekstreyi yükleyin.")).toBe(true);
    expect(EN_ORDER.test("Upload a current statement.")).toBe(true);
    expect(TR_ORDER.test("Bülten, son banka ekstresi yüklendikten sonra hazırlanır.")).toBe(false);
  });
});
