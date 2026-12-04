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
