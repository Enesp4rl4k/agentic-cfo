/**
 * The sentences of the two screens that are the pilot (Bu hafta, Nakit rotası) state facts; they never give an order.
 *
 * Pilot rehearsal 6, finding 2: "Şirket para biriminizi seçin" and "…olası nakit aralığını hesaplayın." were still on
 * Nakit rotası. The guard that should have caught them (backend/tests/test_no_orders_on_pilot_screens.py) only reads the
 * strings the SERVER sends, and its verb list had no "hesaplayın". The texts of these screens live here, in the message
 * files, so they are scanned here, in Turkish and in English.
 *
 * Every string of these namespaces is read, titles included ("Şirket para biriminizi seçin" had no full stop). A button or
 * link label ("Yeni ekstre yükle") uses the bare verb and is not caught: only the polite ending ("-ın/-in") is an order.
 * English labels are imperative by nature, so English is read only where a string is a sentence (ends in a full stop or a
 * question mark). `otherCurrency` is the currency notice both screens draw.
 */
import { describe, expect, it } from "vitest";
import { tr } from "@/lib/i18n/messages/tr";
import { en } from "@/lib/i18n/messages/en";

// Polite imperative endings of the verbs the product uses, as the backend guard lists them, plus the ones it missed.
const TR_ORDER = new RegExp(
  "\\b(" + [
    "yükleyin", "yanıtlayın", "cevaplayın", "seçin", "girin", "onaylayın", "belirleyin", "kontrol edin", "bakın", "arayın",
    "işaretleyin", "ekleyin", "çalıştırın", "gönderin", "bırakın", "açın", "deneyin", "yenileyin", "bekleyin", "başlatın",
    "güncelleyin", "düzeltin", "tamamlayın", "değerlendirin", "inceleyin", "uzlaştırın", "müzakere edin", "yapın", "verin",
    "belirtin", "söyleyin", "yazın", "tıklayın", "kullanın", "kaydedin", "doğrulayın", "paylaşın", "teyit edin", "hatırlatın",
    "konuşun", "erteleyin", "öne çekin", "görüşün", "ödeyin", "tahsil edin",
    "hesaplayın", "hesaplatın", "kontrol ediniz", "seçiniz", "bağlayın", "tanımlayın", "ekstre yükleyin", "karşılaştırın", "gözden geçirin",
  ].join("|") + ")\\b", "i",
);
const EN_ORDER = /^(choose|select|calculate|upload|enter|confirm|check|review|connect|define|answer|wait|click|open|add|send|drop|pay|collect|fix|update|set)\b/i;

function strings(node: unknown, path = ""): [string, string][] {
  if (typeof node === "string") return [[path, node]];
  if (node && typeof node === "object") return Object.entries(node).flatMap(([k, v]) => strings(v, `${path}.${k}`));
  return [];
}

describe("Bu hafta and Nakit rotası", () => {
  it.each([
    ["cashRadar", tr.cashRadar, en.cashRadar], ["buHafta", tr.buHafta, en.buHafta], ["otherCurrency", tr.otherCurrency, en.otherCurrency],
  ] as const)(
    "%s: no sentence gives an order, in Turkish or in English",
    (name, trTree, enTree) => {
      const found = [
        ...strings(trTree, name).filter(([, s]) => TR_ORDER.test(s)).map(([p, s]) => `tr ${p}: ${s}`),
        ...strings(enTree, name).filter(([, s]) => /[.?]$/.test(s.trim()) && EN_ORDER.test(s.trim())).map(([p, s]) => `en ${p}: ${s}`),
      ];
      expect(found, `an order on ${name}:\n  ${found.join("\n  ")}`).toEqual([]);
    },
  );

  it("the guard sees the two sentences it missed", () => {
    expect(TR_ORDER.test("10.000 rastgele denemeyle nakit açığı riskini ve olası nakit aralığını hesaplayın.")).toBe(true);
    expect(TR_ORDER.test("Şirket para biriminizi seçin")).toBe(true);
    expect(EN_ORDER.test("Choose your company currency")).toBe(true);
    expect(TR_ORDER.test("Şirket para birimi henüz seçilmedi")).toBe(false);
  });

  it("the two sentences now state a fact", () => {
    expect(tr.cashRadar.simSubtitle).toBe("10.000 rastgele denemeyle hesaplanan nakit açığı riski ve olası nakit aralığı.");
    expect(tr.otherCurrency.chooseTitle).toBe("Şirket para birimi henüz seçilmedi");
  });
});
