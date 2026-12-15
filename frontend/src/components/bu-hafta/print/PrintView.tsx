"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useSession } from "next-auth/react";
import "@/styles/print.css";
import { PartialNotices, SheetBody } from "@/components/bu-hafta/print/PrintSheet";
import { PrintFooter } from "@/components/bu-hafta/print/PrintFooter";
import { PREPARED_KEY, PrintToolbar } from "@/components/bu-hafta/print/PrintToolbar";
import { useNameMask } from "@/components/bu-hafta/print/useNameMask";
import { useBuHaftaRadar } from "@/hooks/useBuHaftaRadar";
import { useCan } from "@/hooks/useCan";
import { useI18n } from "@/hooks/useI18n";
import { useOrgSettings } from "@/hooks/useOrgSettings";
import { recordPreparedSummary } from "@/lib/api/weekly-summary";
import { formatDateRange, formatDateTime } from "@/lib/format-date";
import { footerPartialText, hiddenSections, includedSections, PRINT_SECTIONS, restrictedSections, type PrintSectionId } from "@/lib/print-sections";
import { hasRoleClass } from "@/lib/roles";

/** How the preparation stands: not yet printed, on record, or printed without a record (and why). */
type RecordState = "none" | "recorded" | "readOnly" | "failed";

/**
 * "Haftalık özet çıktısı": the week's picture as an A4 sheet, built from the same section components as /bu-hafta.
 * The owner ticks what goes on it; the sheet says which sections were left out and which this role is not given.
 * Pressing the button records that a summary was prepared (who, when, which sections), then opens the print window.
 */
export function PrintView() {
  const { t } = useI18n();
  const copy = t.haftalikOzet;
  const { org } = useOrgSettings();
  const locale = org?.locale || "tr-TR";
  const { data: session } = useSession();
  const role = session?.user?.role;
  const mayEdit = useCan("edit").allowed;
  const { query } = useBuHaftaRadar();
  const queryClient = useQueryClient();
  const restricted = useMemo(() => restrictedSections(role, mayEdit), [role, mayEdit]);
  const [ticked, setTicked] = useState<ReadonlySet<PrintSectionId>>(() => new Set(PRINT_SECTIONS));
  const [preparedAt, setPreparedAt] = useState<string | null>(null);
  const [record, setRecord] = useState<RecordState>("none");
  const [printNow, setPrintNow] = useState(false);
  const [hideNames, setHideNames] = useState(false);
  const sheetRef = useRef<HTMLElement>(null);
  const canRecord = hasRoleClass(role, "writer");
  const included = includedSections(ticked, restricted);
  const hidden = hiddenSections(ticked, restricted);

  useNameMask(sheetRef, hideNames);
  useEffect(() => setPreparedAt(new Date().toISOString()), []); // the moment is the browser's until a record gives the server's
  useEffect(() => {
    if (!printNow) return;
    setPrintNow(false);
    window.print();
  }, [printNow]);

  const toggle = useCallback((id: PrintSectionId) => {
    setTicked((current) => {
      const next = new Set(current);
      if (!next.delete(id)) next.add(id);
      return next;
    });
    setRecord("none"); // the paper changed: the record that stands is no longer this paper's
  }, []);

  const toggleNames = useCallback(() => {
    setHideNames((on) => !on);
    setRecord("none");
  }, []);

  const print = useCallback(async () => {
    if (!canRecord) {
      setPreparedAt(new Date().toISOString());
      setRecord("readOnly");
    } else {
      try {
        const saved = await recordPreparedSummary(included, hidden, hideNames);
        setPreparedAt(saved.prepared_at);
        setRecord("recorded");
        await queryClient.invalidateQueries({ queryKey: PREPARED_KEY });
      } catch {
        setPreparedAt(new Date().toISOString());
        setRecord("failed");
      }
    }
    setPrintNow(true);
  }, [canRecord, included, hidden, hideNames, queryClient]);

  const week = query.data?.weeks[0];
  const weekText = week ? formatDateRange(week.start_date, week.end_date, locale) : copy.weekUnknown;
  const preparedText = preparedAt ? formatDateTime(preparedAt, locale) : "";
  const by = session?.user?.name ?? session?.user?.email ?? copy.preparedByUnknown;
  const partial = footerPartialText(copy, hidden.length > 0, hideNames);
  const recordNote = { none: null, recorded: copy.recorded, readOnly: copy.notRecordedReadOnly, failed: copy.notRecordedFailed }[record];
  return (
    <div className="print-desk">
      <PrintToolbar ticked={ticked} restricted={restricted} onToggle={toggle} hideNames={hideNames} onHideNames={toggleNames} onPrint={() => void print()} busy={printNow} locale={locale} canReadPrepared={canRecord} />
      <PrintFooter company={org?.name ?? ""} preparedAt={preparedText} note={copy.footerNote} partial={partial} pageWord={copy.footerPage} />
      <main key={hideNames ? "names-hidden" : "names-shown"} ref={sheetRef} className="print-sheet space-y-6">
        <header className="space-y-2 border-b-2 border-foreground pb-3">
          <h1 className="m-0 text-2xl">{copy.sheetTitle}</h1>
          <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-sm">
            <dt className="text-muted-foreground">{copy.company}</dt>
            <dd className="m-0 font-semibold">{org?.name ?? ""}</dd>
            <dt className="text-muted-foreground">{copy.week}</dt>
            <dd className="m-0">{weekText}</dd>
            <dt className="text-muted-foreground">{copy.preparedAt}</dt>
            <dd className="m-0">{preparedText}</dd>
            <dt className="text-muted-foreground">{copy.preparedBy}</dt>
            <dd className="m-0">{by}</dd>
          </dl>
          {recordNote && <p data-testid="record-note" className="m-0 text-xs text-muted-foreground">{recordNote}</p>}
        </header>
        <PartialNotices hidden={hidden} restricted={restricted} namesHidden={hideNames} />
        <SheetBody included={included} />
        {/* The footer of each printed page is drawn by the paper's margin boxes; this is how it reads on screen. */}
        <p data-testid="footer-preview" className="m-0 border-t border-border pt-2 text-xs text-muted-foreground print:hidden">
          {[org?.name, preparedText, partial].filter(Boolean).join(" · ")}<br />{copy.footerNote}
        </p>
      </main>
    </div>
  );
}
