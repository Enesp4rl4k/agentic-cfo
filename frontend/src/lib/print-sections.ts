/**
 * The sections of the weekly summary sheet (the print view of /bu-hafta), in the order they are printed, and who
 * gets which. Pure functions, no I/O. The ids are the backend's own list (`services/weekly_summary.SECTION_IDS`).
 */
import { hasRoleClass, isReadOnlyViewer } from "@/lib/roles";

export const PRINT_SECTIONS = ["cash", "payables", "receivables", "overdue", "promises", "obligations", "change", "waiting"] as const;
export type PrintSectionId = (typeof PRINT_SECTIONS)[number];

/**
 * The sections a role is not given the data for, mirrored from the screen components' own checks (a read-only member
 * has no promises, no comparison with last week and no waiting list; the promises are the owner's statements, a
 * writer's to read; the waiting list is a writer's to answer). They are listed on the paper, never silently dropped.
 */
export function restrictedSections(role: string | null | undefined, mayEdit: boolean): PrintSectionId[] {
  const restricted: PrintSectionId[] = [];
  if (!hasRoleClass(role, "writer")) restricted.push("promises");
  if (isReadOnlyViewer(role)) restricted.push("change");
  if (!mayEdit) restricted.push("waiting");
  return restricted;
}

/** The sections on the paper: ticked and not restricted, in print order. */
export function includedSections(ticked: ReadonlySet<PrintSectionId>, restricted: readonly PrintSectionId[]): PrintSectionId[] {
  return PRINT_SECTIONS.filter((id) => ticked.has(id) && !restricted.includes(id));
}

/** The sections the owner left out on purpose (not the restricted ones), in print order. */
export function hiddenSections(ticked: ReadonlySet<PrintSectionId>, restricted: readonly PrintSectionId[]): PrintSectionId[] {
  return PRINT_SECTIONS.filter((id) => !ticked.has(id) && !restricted.includes(id));
}

/** A CSS string literal for `content: "..."`: quotes, backslashes and line breaks cannot end it early. */
export function cssString(text: string): string {
  return `"${text.replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/[\r\n]+/g, " ")}"`;
}

/** The "Kısmi özet" line of the footer: what was left out (sections, party names, or both), or null for a whole sheet. */
export function footerPartialText(
  copy: { footerPartial: string; footerPartialNames: string; footerPartialBoth: string },
  sectionsHidden: boolean,
  namesHidden: boolean,
): string | null {
  if (sectionsHidden && namesHidden) return copy.footerPartialBoth;
  if (sectionsHidden) return copy.footerPartial;
  return namesHidden ? copy.footerPartialNames : null;
}
