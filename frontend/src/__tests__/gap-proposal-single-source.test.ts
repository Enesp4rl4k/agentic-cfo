/**
 * The gap card on /nakit-radari, on /bu-hafta and on the printed sheet all draw `Shortfall.actions` as the API sends
 * it (`CashStatus.Shortfall`); the sentences are made only by the backend table (`services/gap_proposals.py`).
 * No screen, print view or message file may carry a proposal sentence of its own that could reach the wrong kind of item.
 */
import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

const SRC = path.resolve(__dirname, "..");
const PHRASES = ["tedarikçiyle görüşülebilir", "vade uzatımı", "bankayla görüşülebilir", "Öne çekilebilecek tahsilat", "Vadesi uzatılabilecek ödeme", "kredi limiti"];

function sources(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const full = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === "__tests__" || e.name === "generated" ? [] : sources(full);
    return /\.(ts|tsx)$/.test(e.name) ? [full] : [];
  });
}

describe("proposal sentences", () => {
  it("are written nowhere in the frontend", () => {
    const hits = sources(SRC).flatMap((f) => PHRASES.filter((p) => fs.readFileSync(f, "utf-8").includes(p)).map((p) => `${path.relative(SRC, f)}: ${p}`));
    expect(hits).toEqual([]);
  });

  it("reach the card only through the radar's own actions", () => {
    const card = fs.readFileSync(path.join(SRC, "components/radar/CashStatus.tsx"), "utf-8");
    expect(card).toContain("gap.actions.map");
    expect(card).toContain("action.title");
    expect(card).toContain("action.detail");
  });
});
