/**
 * The Turkish messages carry no English leftovers an owner would read: product jargon (What-If, Monte Carlo,
 * Workspace, the OODA verbs), raw field words. A new one fails here instead of reaching a screen.
 */
import { describe, it, expect } from "vitest";
import { tr } from "@/lib/i18n/messages/tr";

function leaves(node: unknown, prefix = ""): [string, string][] {
  if (typeof node === "string") return [[prefix, node]];
  if (Array.isArray(node)) return node.flatMap((v, i) => leaves(v, `${prefix}[${i}]`));
  if (node && typeof node === "object") return Object.entries(node).flatMap(([k, v]) => leaves(v, prefix ? `${prefix}.${k}` : k));
  return [];
}

const JARGON = /\b(What-If|Monte Carlo|OBSERVE|ORIENT|DECIDE|Workspace|Key Risk Indicators|Command Center|C-Suite|Dashboard|Cash Runway|Benchmark)\b/;
// Words an owner never needs: the weekly loop's English verbs, as an eyebrow or a footer.
const OODA = /\b(OBSERVE|ORIENT|DECIDE|ACT)\b/;

describe("Turkish messages", () => {
  it("carry no English product jargon", () => {
    const hits = leaves(tr).filter(([, v]) => JARGON.test(v)).map(([k, v]) => `${k} = ${v}`);
    expect(hits).toEqual([]);
  });

  it("write the weekly loop in Turkish", () => {
    expect(tr.ooda.eyebrow).not.toMatch(OODA);
    expect(tr.ooda.steps.map((s) => s.verb)).toEqual(["Gözle", "Yönel", "Karar ver", "Harekete geç"]);
  });

  it("name every menu entry and group in Turkish words", () => {
    const entries = leaves({ menu: tr.menu, nav: tr.nav }).map(([, v]) => v);
    expect(entries.filter((v) => /\b(Command|Center|Suite|Monte|Carlo|Dashboard|Settings|Workspace)\b/.test(v))).toEqual([]);
  });
});
