"use client";

import { useEffect, type RefObject } from "react";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useI18n } from "@/hooks/useI18n";
import { buildMasker, findParties, type MaskLabels } from "@/lib/print-mask";

const ATTRIBUTES = ["aria-label", "title", "alt", "placeholder"] as const;

type Masker = (text: string) => string;

/** The masker for the parties named in every figure the page has read so far. */
function currentMasker(client: QueryClient, labels: MaskLabels): Masker {
  const sources = client.getQueryCache().getAll().map((q) => ({ key: JSON.stringify(q.queryKey), data: q.state.data }));
  return buildMasker(findParties(sources), labels);
}

/** What a node said before it was masked, so a later pass (with more names known) starts from the real text, not a placeholder. */
type Seen = { raw: string; masked: string };

function maskNode(node: Text, mask: Masker, seen: WeakMap<Node, Seen>) {
  const before = seen.get(node);
  const raw = before && before.masked === node.data ? before.raw : node.data;
  const masked = mask(raw);
  seen.set(node, { raw, masked });
  if (node.data !== masked) node.data = masked;
}

function maskAttributes(el: Element, mask: Masker, seen: WeakMap<Node, Seen>) {
  for (const name of ATTRIBUTES) {
    const value = el.getAttribute(name);
    if (value === null) continue;
    const key = el.attributes.getNamedItem(name);
    const before = key ? seen.get(key) : undefined;
    const raw = before && before.masked === value ? before.raw : value;
    const masked = mask(raw);
    if (key) seen.set(key, { raw, masked });
    if (value !== masked) el.setAttribute(name, masked);
  }
}

function maskTree(root: Element, mask: Masker, seen: WeakMap<Node, Seen>) {
  const walker = root.ownerDocument.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  const nodes: Node[] = [root];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const n of nodes) {
    if (n.nodeType === Node.TEXT_NODE) maskNode(n as Text, mask, seen);
    else if (n.nodeType === Node.ELEMENT_NODE) maskAttributes(n as Element, mask, seen);
  }
}

/**
 * While `enabled`, every party name inside `rootRef` is replaced by its placeholder, in the text and in the labels a
 * screen reader reads. The names come from the figures the page has loaded (the query cache), so a section that loads
 * later is masked as it appears; the sheet is the same DOM that is printed, so the paper and the screen agree.
 */
export function useNameMask(rootRef: RefObject<HTMLElement | null>, enabled: boolean) {
  const client = useQueryClient();
  const { t } = useI18n();
  const copy = t.haftalikOzet;
  const { maskCustomer, maskSupplier, maskPayee, maskParty } = copy;
  useEffect(() => {
    const root = rootRef.current;
    if (!enabled || !root) return;
    const labels: MaskLabels = { customer: maskCustomer, supplier: maskSupplier, payee: maskPayee, party: maskParty };
    const seen = new WeakMap<Node, Seen>();
    let running = false;
    const apply = () => {
      if (running) return;
      running = true;
      observer.disconnect();
      maskTree(root, currentMasker(client, labels), seen);
      observer.observe(root, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: [...ATTRIBUTES] });
      running = false;
    };
    const observer = new MutationObserver(apply);
    const unsubscribe = client.getQueryCache().subscribe(apply);
    apply();
    return () => {
      observer.disconnect();
      unsubscribe();
    };
  }, [client, enabled, rootRef, maskCustomer, maskSupplier, maskPayee, maskParty]);
}
