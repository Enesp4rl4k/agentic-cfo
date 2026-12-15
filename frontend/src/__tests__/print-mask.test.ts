/** `lib/print-mask.ts`: which parties a set of figures names, and the text with each of them replaced by one placeholder. */
import { describe, it, expect } from "vitest";
import { buildMasker, findParties, type MaskLabels } from "@/lib/print-mask";

const labels: MaskLabels = { customer: "Müşteri {n}", supplier: "Tedarikçi {n}", payee: "Alıcı {n}", party: "Taraf {n}" };
const sources = [
  { key: '["cash-radar"]', data: { weeks: [{ payables: [{ counterparty: "İstanbul Yıldız Tekstil A.Ş.", instrument: "invoice", direction: "payable" }, { counterparty: "GİB / SGK", instrument: "tax" }, { counterparty: "Personel", instrument: "recurring" }, { counterparty: "Mal Sahibi A.Ş.", description: "Kira", instrument: "recurring" }, { counterparty: "SGK prim ödemesi", description: "SGK prim ödemesi (Düzenli Ödeme)", instrument: "recurring" }], receivables: [{ counterparty: "Işık Gıda Ltd." }] }] } },
  { key: '["briefing"]', data: { promises: { this_week: { items: [{ counterparty: "IŞIK GIDA LTD." }] } } } },
];

describe("findParties", () => {
  it("finds each party once, whatever its casing, with a role from the document", () => {
    const parties = findParties(sources);
    expect(parties.map((p) => p.role).sort()).toEqual(["customer", "payee", "supplier"]);
  });

  it("does not take the label of a recurring payment for a party", () => {
    expect(findParties(sources).map((p) => p.name)).not.toContain("SGK prim ödemesi");
  });

  it("does not take a statement row's description for a party when the radar knows it as a recurring label", () => {
    const parties = findParties([...sources, { key: '["review"]', data: { rows: [{ counterparty: "SGK prim ödemesi" }] } }]);
    expect(parties.map((p) => p.name)).not.toContain("SGK prim ödemesi");
  });

  it("does not take the state or the staff for a party", () => {
    const names = findParties(sources).map((p) => p.name);
    expect(names).not.toContain("GİB / SGK");
    expect(names).not.toContain("Personel");
  });

  it("calls a party that is both a customer and a supplier just a party", () => {
    const both = findParties([{ key: "x", data: { a: { counterparty: "Çift Ltd.", direction: "receivable" }, b: { counterparty: "ÇİFT LTD", direction: "payable" } } }]);
    expect(both).toEqual([{ name: "ÇİFT LTD", role: "party" }]);
  });
});

describe("buildMasker", () => {
  const mask = buildMasker(findParties(sources), labels);

  it("replaces a name written in capitals, in small letters, with or without dots and diacritics", () => {
    expect(mask("İSTANBUL YILDIZ TEKSTİL A.Ş.")).toBe("Tedarikçi 1");
    expect(mask("istanbul yıldız tekstil aş fatura")).toBe("Tedarikçi 1 fatura");
    expect(mask("ISTANBUL YILDIZ TEKSTIL AS")).toBe("Tedarikçi 1");
  });

  it("gives one party one placeholder wherever its name is written, inside a sentence too", () => {
    expect(mask("Işık Gıda Ltd. ve IŞIK GIDA LTD. ve ışık gıda ltd'ye")).toBe("Müşteri 1 ve Müşteri 1 ve Müşteri 1'ye");
    expect(mask("Alacak: işık gıda ltd. (₺1.000,00)")).toBe("Alacak: Müşteri 1 (₺1.000,00)");
  });

  it("leaves other text and other words that merely contain a letter run alone", () => {
    expect(mask("Kira ödemesi Personel GİB / SGK")).toBe("Kira ödemesi Personel GİB / SGK");
    expect(buildMasker([{ name: "Ali", role: "customer" }], labels)("Kalite ve Ali'ye ve ALİ")).toBe("Kalite ve Müşteri 1'ye ve Müşteri 1");
  });

  it("numbers by name, so the numbers do not depend on what loaded first", () => {
    const a = buildMasker([{ name: "Zeta A.Ş.", role: "supplier" }, { name: "Alfa A.Ş.", role: "supplier" }], labels);
    const b = buildMasker([{ name: "Alfa A.Ş.", role: "supplier" }, { name: "Zeta A.Ş.", role: "supplier" }], labels);
    expect([a("Alfa A.Ş."), a("Zeta A.Ş.")]).toEqual(["Tedarikçi 1", "Tedarikçi 2"]);
    expect([b("Alfa A.Ş."), b("Zeta A.Ş.")]).toEqual(["Tedarikçi 1", "Tedarikçi 2"]);
  });

  it("prefers the longest name: a short name inside a long one does not cut it", () => {
    const m = buildMasker([{ name: "Ana", role: "customer" }, { name: "Ana Tedarikçi A.Ş.", role: "supplier" }], labels);
    expect(m("Ana Tedarikçi A.Ş. ve Ana")).toBe("Tedarikçi 1 ve Müşteri 1");
  });
});
