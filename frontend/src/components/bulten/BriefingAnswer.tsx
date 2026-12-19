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

type PreviousAnswer = {
  response?: BriefingResponse;
  action_title?: string;
  answered_at?: string;
  week_start?: string;
  same_action?: boolean;
};

const DAY_MS = 24 * 3600 * 1000;

function answerDay(answeredAt: string | undefined, locale: string): string {
  return answeredAt ? formatDate(businessToday(new Date(answeredAt)), locale) : "";
}

/** The Monday of the calendar week a day (YYYY-MM-DD) falls in, as a day number. */
function mondayOf(day: string): number {
  const ms = Date.parse(`${day.slice(0, 10)}T00:00:00Z`);
  return Math.floor(ms / DAY_MS) - ((new Date(ms).getUTCDay() + 6) % 7);
}

/** True when the earlier answer was given in the calendar week right before the briefing's week. */
function isLastWeek(answeredAt: string | undefined, weekStart: string): boolean {
  if (!answeredAt || Number.isNaN(Date.parse(weekStart))) return false;
  return mondayOf(weekStart) - mondayOf(businessToday(new Date(answeredAt))) === 7;
}

/**
 * An answer given before, said as history in one plain line. It is never shown as the answer to the action on screen
 * when the action is asked again: an earlier proposal of the week ("Önceki öneriye…"), or the same action in an earlier
 * week ("Geçen hafta yanıtınız…": it came back, so it is asked again).
 */
function previousLine(
  previous: PreviousAnswer | null | undefined,
  copy: BultenCopy,
  locale: string,
  weekStart: string,
  label?: string,
) {
  if (!previous?.response || !label) return null;
  const day = answerDay(previous.answered_at, locale);
  if (previous.same_action) {
    const template = isLastWeek(previous.answered_at, weekStart) ? copy.lastWeekAnswer : copy.earlierAnswer;
    return template.replace("{answer}", label).replace("{date}", day);
  }
  const title = previous.action_title ?? "";
  const subject = title.includes(": ") ? title.slice(title.indexOf(": ") + 2) : title;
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
  const stored = briefing.answer as { response?: BriefingResponse; carried?: boolean; answered_at?: string } | null | undefined;
  const recorded = stored?.response;
  const recordedLabel = buttons.find(([response]) => response === recorded)?.[1];
  if (recordedLabel && !changing) {
    // Answered: say what is on record, once. Nothing asks again; changing it is the person's own step.
    return (
      <Card className="space-y-2 p-5" data-testid="briefing-recorded">
        <p className="m-0 text-sm font-medium">{copy.recorded.replace("{answer}", recordedLabel)}</p>
        {recorded === "done" && <p className="m-0 text-sm text-muted-foreground">{copy.savedDoneUnverified}</p>}
        {stored?.carried && (
          <p className="m-0 text-sm text-muted-foreground" data-testid="briefing-carried">
            {copy.carriedAnswer.replace("{date}", answerDay(stored.answered_at, locale))}
          </p>
        )}
        <Button type="button" variant="outline" className="min-h-[44px]" onClick={() => setChanging(true)}>
          {copy.change}
        </Button>
      </Card>
    );
  }
  const previous = briefing.previous_answer as PreviousAnswer | null | undefined;
  const history = previousLine(previous, copy, locale, briefing.week_start, buttons.find(([response]) => response === previous?.response)?.[1]);
  return (
    <Card className="space-y-3 p-5 print:hidden">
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
