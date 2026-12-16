import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { en } from "@/lib/i18n/messages/en";
import { tr } from "@/lib/i18n/messages/tr";

/**
 * What the product says about the AI must come from the server's setting (`LLM_DATA_MODE`, `ai_enabled`, the privacy
 * overview's `ai` block), never from a sentence that names a provider or a default. Two screens once disagreed: the
 * privacy page said "varsayılan: maskeli, DeepSeek" while the landing page and /chat said the AI is off.
 */
const PROVIDERS = /deepseek|openai|anthropic|gemini|mistral|llama|\bgpt[- ]?\d/i;
const DEFAULT_CLAIM = /varsayılan:\s*maskeli|default:\s*masked|varsayılan olarak kapalı|off by default|varsayılan (?:olarak )?açık/i;

function strings(node: unknown, path = ""): [string, string][] {
  if (typeof node === "string") return [[path, node]];
  if (Array.isArray(node)) return node.flatMap((v, i) => strings(v, `${path}[${i}]`));
  if (node && typeof node === "object") return Object.entries(node).flatMap(([k, v]) => strings(v, path ? `${path}.${k}` : k));
  return [];
}

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) return name === "__tests__" || name === "generated" ? [] : sources(full);
    return /\.tsx$/.test(name) ? [full] : [];
  });
}

describe("what the user-facing text claims about the AI", () => {
  for (const [name, messages] of [["tr", tr], ["en", en]] as const) {
    it(`${name}: names no provider`, () => {
      const hits = strings(messages).filter(([, text]) => PROVIDERS.test(text)).map(([path]) => path);
      expect(hits).toEqual([]);
    });

    it(`${name}: states no hardcoded default mode or default on/off for the AI`, () => {
      const hits = strings(messages).filter(([, text]) => DEFAULT_CLAIM.test(text)).map(([path]) => path);
      expect(hits).toEqual([]);
    });
  }

  it("no component hardcodes a provider name or a default mode in its text", () => {
    const hits = sources("src").filter((file) => {
      const text = readFileSync(file, "utf-8");
      return PROVIDERS.test(text) || DEFAULT_CLAIM.test(text);
    });
    expect(hits).toEqual([]);
  });

  it("the privacy page's AI line is the server's own: off says nothing is sent, on says mode and provider as configured", () => {
    const t = tr.settingsPrivacy.thirdParties;
    expect(t.aiOff).toBe("Yapay zekâ bu ortamda kapalı; şirket veriniz hiçbir modele gönderilmiyor.");
    expect(t.aiOn).toContain("{mode}");
    expect(t.aiOn).toContain("{provider}");
  });
});
