"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useCan } from "@/hooks/useCan";
import { useI18n } from "@/hooks/useI18n";
import { businessToday } from "@/lib/businessDate";
import { formatDate } from "@/lib/format-date";
import { respondToMondayBriefing, type BriefingResponse, type MondayBriefing } from "@/lib/api/briefing";

const BRIEFING_KEY = ["monday-briefing"];

type BultenCopy = ReturnType<typeof useI18n>["t"]["bulten"];

type PreviousAnswer = { response?: BriefingResponse; action_title?: string; answered_at?: string };

/**
 * An answer given to an EARLIER proposal of the same week, said as history in one plain line. It is never shown as the
 * answer to the action on screen: the owner answered something else.
 */
function previousLine(previous: PreviousAnswer | null | undefined, copy: BultenCopy, locale: string, label?: string) {
  if (!previous?.response || !label) return null;
  const title = previous.action_title ?? "";
  const subject = title.includes(": ") ? title.slice(title.indexOf(": ") + 2) : title;
  const day = previous.answered_at ? formatDate(businessToday(new Date(previous.answered_at)), locale) : "";
  return copy.previousAnswer
    .replace("{answer}", label)
    .replace("{subject}", subject)
    .replace("{date}", day)
    .replace(" — ,", ",")
    .replace(/, \.$/, ".");
}

/** The owner's answer to the week's proposed action: Yaptım / Ertele / Gerek yok. Shared by /bulten and /bu-hafta. */
export function BriefingAnswer({ briefing, copy }: Readonly<{ briefing: MondayBriefing; copy: BultenCopy }>) {
  const queryClient = useQueryClient();
  const { locale } = useI18n();
  const can = useCan("edit"); // the answer is a writer's (POST /briefing/monday/respond): a read-only member is not shown buttons that 403
  const [changing, setChanging] = useState(false);
  const answer = useMutation({
    mutationFn: (response: BriefingResponse) =>
      respondToMondayBriefing(response, briefing.week_start, briefing.fingerprint),
    // The server holds the answer: reload the briefing and it comes back with it (and stays after a reload).
    onSuccess: () => {
      setChanging(false);
      void queryClient.invalidateQueries({ queryKey: BRIEFING_KEY });
    },
    // 409: the briefing changed after it was loaded (or there is no analysis yet).
    // Load the current one so the owner answers what is true now.
    onError: (error) => {
      if ((error as { status?: number }).status === 409) {
        void queryClient.invalidateQueries({ queryKey: BRIEFING_KEY });
      }
    },
  });
  const buttons: [BriefingResponse, string][] = [
    ["done", copy.done],
    ["deferred", copy.deferred],
    ["dismissed", copy.dismissed],
  ];
  if (!can.allowed) return null;
  const recorded = (briefing.answer as { response?: BriefingResponse } | null | undefined)?.response;
  const recordedLabel = buttons.find(([response]) => response === recorded)?.[1];
  if (recordedLabel && !changing) {
    // Answered: say what is on record, once. Nothing asks again; changing it is the person's own step.
    return (
      <Card className="space-y-2 p-5" data-testid="briefing-recorded">
        <p className="m-0 text-sm font-medium">{copy.recorded.replace("{answer}", recordedLabel)}</p>
        {recorded === "done" && <p className="m-0 text-sm text-muted-foreground">{copy.savedDoneUnverified}</p>}
        <Button type="button" variant="outline" className="min-h-[44px]" onClick={() => setChanging(true)}>
          {copy.change}
        </Button>
      </Card>
    );
  }
  const previous = briefing.previous_answer as PreviousAnswer | null | undefined;
  const history = previousLine(previous, copy, locale, buttons.find(([response]) => response === previous?.response)?.[1]);
  return (
    <Card className="space-y-3 p-5">
      <h2 className="tc-display m-0 text-[22px] leading-tight">{copy.answerTitle}</h2>
      {history && (
        <p className="m-0 text-sm text-muted-foreground" data-testid="briefing-previous-answer">
          {history}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {buttons.map(([response, label], index) => (
          <Button
            key={response}
            type="button"
            variant={index === 0 ? "default" : "outline"}
            className="min-h-[44px]"
            disabled={answer.isPending}
            onClick={() => answer.mutate(response)}
          >
            {label}
          </Button>
        ))}
      </div>
      {answer.isPending && <p className="m-0 text-sm text-muted-foreground">{copy.saving}</p>}
      {/* Saved is said only once the server has answered that it is. */}
      {answer.isSuccess && (
        <p className="m-0 text-sm">
          {answer.variables === "done" ? copy.savedDoneUnverified : copy.saved}
        </p>
      )}
      {answer.isError && (
        <p className="m-0 text-sm text-destructive" role="alert">
          {copy.saveFailed} {answer.error instanceof Error ? answer.error.message : ""}
        </p>
      )}
    </Card>
  );
}
