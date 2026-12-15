import { describe, expect, it } from "vitest";
import { mailtoLink, whatsappLink } from "@/lib/reminder-links";

const body = "Sayın Çağlar Şahin Ltd. Yetkilisi,\n\nVade 12 Kasım 2026, ₺1.200,00 & %5 (ğüşıöç)";

describe("reminder links", () => {
  it("builds a mailto with no recipient unless the record has one, and encodes subject and body", () => {
    const link = mailtoLink("Vadesi geçen ödemeler: Örnek Ltd.", body);
    expect(link.startsWith("mailto:?subject=")).toBe(true);
    const query = new URLSearchParams(link.slice("mailto:?".length));
    expect(query.get("subject")).toBe("Vadesi geçen ödemeler: Örnek Ltd.");
    expect(query.get("body")).toBe(body);
    expect(link).not.toMatch(/[ \n]/);
    expect(mailtoLink("s", "b", " ayse@ornek.com ")).toBe("mailto:ayse%40ornek.com?subject=s&body=b");
  });

  it("builds a wa.me link with no number unless the record has one, and encodes the text", () => {
    const link = whatsappLink(body);
    expect(link.startsWith("https://wa.me/?text=")).toBe(true);
    expect(decodeURIComponent(link.slice("https://wa.me/?text=".length))).toBe(body);
    expect(link).not.toMatch(/[ \n]/);
    expect(whatsappLink("a", null)).toBe("https://wa.me/?text=a");
    expect(whatsappLink("a", "+90 532 000 00 00")).toBe("https://wa.me/905320000000?text=a");
  });
});
