/**
 * "Müşteri ve tedarikçi adlarını gizle": the names of the sheet's parties, found in the figures the sheet is made of,
 * and the text with each of them replaced by one placeholder per party ("Müşteri 1", "Tedarikçi 2" ...).
 *
 * Matching ignores case, Turkish diacritics (İ, ı, I and i are one letter here), dots and runs of spaces, so a name
 * typed "ANA TEDARİKÇİ A.Ş." in a description still finds "Ana Tedarikçi AŞ". Placeholders are numbered by the
 * name's alphabetical order within its role, so the same names always get the same numbers whatever loaded first.
 */

export type PartyRole = "customer" | "supplier" | "payee" | "party";

/** Keys that hold the name of a party in the API's figures. */
const NAME_KEYS: ReadonlySet<string> = new Set(["counterparty", "customer", "vendor", "party_name"]);
/** Words that name a kind of payee, a public office or the staff: not a customer's or supplier's name. */
const NOT_A_PARTY: ReadonlySet<string> = new Set(["personel", "calisan", "calisanlar", "gib", "sgk", "gib sgk", "vergi dairesi"]);
const MAX_DEPTH = 14;
const MIN_NAME = 2;
const FOLD: Readonly<Record<string, string>> = {
  ı: "i", İ: "i", I: "i", ş: "s", Ş: "s", ğ: "g", Ğ: "g", ü: "u", Ü: "u", ö: "o", Ö: "o", ç: "c", Ç: "c",
  â: "a", Â: "a", î: "i", Î: "i", û: "u", Û: "u",
};
const SKIPPED = new Set([".", ",", ";"]);

type Folded = { text: string; at: number[] };

/** One letter in, one letter out (a folded text is as long as the original, so a match maps back to the original). */
function foldChar(ch: string): string {
  return FOLD[ch] ?? ch.toLowerCase().replace(/̇/g, "");
}

/** Folded text for matching: dots, commas and quotes dropped, spaces collapsed; `at[i]` is where letter i sits in the original. */
function fold(text: string): Folded {
  const out: string[] = [];
  const at: number[] = [];
  let space = true;
  for (let i = 0; i < text.length; i += 1) {
    const ch = text.charAt(i);
    if (SKIPPED.has(ch)) continue;
    if (/\s/.test(ch)) {
      if (!space) { out.push(" "); at.push(i); }
      space = true;
    } else {
      out.push(foldChar(ch));
      at.push(i);
      space = false;
    }
  }
  while (out.at(-1) === " ") { out.pop(); at.pop(); }
  return { text: out.join(""), at };
}

const isLetter = (ch: string | undefined): boolean => ch !== undefined && /[a-z0-9]/.test(ch);

/** A recurring payment is named by what it is ("Personel maaş ödemesi") unless the statement also gave a different payee. */
function isLabel(node: Record<string, unknown>): boolean {
  const who = typeof node.counterparty === "string" ? fold(node.counterparty).text : "";
  const what = typeof node.description === "string" ? fold(node.description).text : "";
  return !what || what.startsWith(who); // the radar writes "<label> (Düzenli Ödeme)"
}

/** What a recurring payment is called, wherever else the same words are written as a party (a statement row's "counterparty"). */
function labelsIn(value: unknown, labels: Set<string>, depth = 0) {
  if (depth > MAX_DEPTH || value === null || typeof value !== "object") return;
  if (Array.isArray(value)) {
    for (const entry of value) labelsIn(entry, labels, depth + 1);
    return;
  }
  const node = value as Record<string, unknown>;
  if (node.instrument === "recurring" && typeof node.counterparty === "string" && isLabel(node)) labels.add(fold(node.counterparty).text);
  for (const child of Object.values(node)) labelsIn(child, labels, depth + 1);
}

function roleOf(node: Record<string, unknown>, hint: string): PartyRole | null {
  if (node.instrument === "tax") return null; // GİB / SGK is the state, not a party of the company
  if (node.instrument === "recurring") return isLabel(node) ? null : "payee";
  if (node.direction === "receivable") return "customer";
  if (node.direction === "payable") return "supplier";
  if (/receiv|promis|chase|customer|musteri/i.test(hint)) return "customer";
  if (/payab|supplier|vendor/i.test(hint)) return "supplier";
  return "party";
}

function add(found: Map<string, { name: string; role: PartyRole }>, name: string, role: PartyRole) {
  const key = fold(name).text;
  if (key.length < MIN_NAME || NOT_A_PARTY.has(key.replace(/[^a-z0-9 ]/g, "").trim())) return;
  const known = found.get(key);
  found.set(key, { name: name.trim(), role: known && known.role !== role ? "party" : role });
}

function walk(value: unknown, hint: string, depth: number, found: Map<string, { name: string; role: PartyRole }>) {
  if (depth > MAX_DEPTH || value === null || typeof value !== "object") return;
  if (Array.isArray(value)) {
    for (const entry of value) walk(entry, hint, depth + 1, found);
    return;
  }
  const node = value as Record<string, unknown>;
  for (const [key, child] of Object.entries(node)) {
    if (NAME_KEYS.has(key) && typeof child === "string" && child.trim()) {
      const role = roleOf(node, hint);
      if (role) add(found, child, role);
    } else {
      walk(child, `${hint}.${key}`, depth + 1, found);
    }
  }
}

/** The parties named anywhere in `sources` (each a query's data, with the key it was read under). */
export function findParties(sources: ReadonlyArray<{ key: string; data: unknown }>): { name: string; role: PartyRole }[] {
  const found = new Map<string, { name: string; role: PartyRole }>();
  const labels = new Set<string>();
  for (const s of sources) {
    walk(s.data, s.key, 0, found);
    labelsIn(s.data, labels);
  }
  return [...found].filter(([key]) => !labels.has(key)).map(([, party]) => party);
}

export type MaskLabels = Readonly<Record<PartyRole, string>>;

/** A function that replaces every one of `parties` in a text; the same party always gets the same placeholder. */
export function buildMasker(parties: ReadonlyArray<{ name: string; role: PartyRole }>, labels: MaskLabels): (text: string) => string {
  const counters: Record<PartyRole, number> = { customer: 0, supplier: 0, payee: 0, party: 0 };
  const entries = [...parties]
    .map((p) => ({ ...p, folded: fold(p.name).text }))
    .sort((a, b) => a.folded.localeCompare(b.folded))
    .map((p) => {
      counters[p.role] += 1;
      return { folded: p.folded, dot: p.name.trim().endsWith("."), label: labels[p.role].replace("{n}", String(counters[p.role])) };
    })
    .sort((a, b) => b.folded.length - a.folded.length); // the longest name first: "Ana Tedarikçi AŞ" before "Ana"
  return (text: string): string => {
    if (!text || entries.length === 0) return text;
    const f = fold(text);
    let out = "";
    let from = 0;
    let i = 0;
    while (i < f.text.length) {
      const hit = isLetter(f.text[i - 1]) ? undefined : entries.find((e) => matchesAt(f.text, i, e.folded));
      if (!hit) { i += 1; continue; }
      const end = i + hit.folded.length;
      out += text.slice(from, f.at[i]) + hit.label;
      from = f.at[end - 1] + 1;
      if (hit.dot && text[from] === ".") from += 1; // "A.Ş." ends in the dot that is part of the name
      i = end;
    }
    return out + text.slice(from);
  };
}

/** A name matches where it starts a word; a short name must also end one, so "Ali" does not hide inside "Kalite". */
function matchesAt(text: string, i: number, name: string): boolean {
  if (!text.startsWith(name, i)) return false;
  return name.length >= 5 || !isLetter(text[i + name.length]);
}
