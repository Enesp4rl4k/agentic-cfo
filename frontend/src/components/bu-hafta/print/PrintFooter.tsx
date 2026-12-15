"use client";

import { cssString } from "@/lib/print-sections";

/**
 * The footer of every page, as the paper's own page margin boxes: company, preparation time, the fixed sentence, and
 * "Sayfa x / y" (the browser counts the pages). A sheet with sections left out says so here too, so any single page
 * reads as part of a partial summary.
 */
export function PrintFooter({ company, preparedAt, note, partial, pageWord }: Readonly<{
  company: string;
  preparedAt: string;
  note: string;
  partial: string | null;
  pageWord: string;
}>) {
  const first = [company, preparedAt, partial].filter(Boolean).join(" · ");
  const css = `@page {
  @bottom-left { content: ${cssString(first)} "\\A" ${cssString(note)}; white-space: pre-wrap; font: 8pt sans-serif; color: #000; text-align: left; vertical-align: top; width: 80%; }
  @bottom-right { content: ${cssString(`${pageWord} `)} counter(page) " / " counter(pages); font: 8pt sans-serif; color: #000; text-align: right; vertical-align: top; }
}`;
  return <style data-testid="print-footer">{css}</style>;
}
