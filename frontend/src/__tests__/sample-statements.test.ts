import { describe, expect, it } from "vitest";
import { getMessages } from "@/lib/i18n";

describe("sample statements on the upload screen", () => {
  it("has its texts in both locales", () => {
    const tr = getMessages("tr").upload.sampleStatements;
    const en = getMessages("en").upload.sampleStatements;
    expect(tr.title).toBe("Örnek ekstre indir");
    expect(en.title).toBe("Download sample statements");
    for (const m of [tr, en]) {
      expect(m.body.length).toBeGreaterThan(40);
      expect(m.tl).toContain("TL");
      expect(m.usd).toContain("USD");
    }
    expect(tr.body).not.toBe(en.body);
  });
});

describe("guest sample label", () => {
  it("names the fictitious company and the demo approval in both locales", () => {
    const tr = getMessages("tr").demo;
    const en = getMessages("en").demo;
    expect(tr.sampleLabel).toBe("Örnek veri — Örnek Ticaret A.Ş. (kurgusal şirket)");
    expect(en.sampleLabel).toContain("fictitious");
    expect(tr.sampleApprovedNote).toContain("demo kurulumu");
    expect(en.sampleApprovedNote).toContain("demo setup");
  });
  it("says the downloadable files are a dated sample and does not claim the system cannot read them", () => {
    const tr = getMessages("tr").upload.sampleStatements.body;
    const en = getMessages("en").upload.sampleStatements.body;
    expect(tr).toContain("sabit tarihli");
    expect(en).toContain("dated sample");
    expect(tr).not.toContain("okuyamayacağı");
    expect(en).not.toContain("cannot read");
  });
});
