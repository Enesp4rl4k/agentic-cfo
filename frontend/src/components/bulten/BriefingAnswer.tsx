"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { useI18n } from "@/hooks/useI18n";
import { useCan } from "@/hooks/useCan";
import { respondToMondayBriefing, type BriefingResponse, type MondayBriefing } from "@/lib/api/briefing";

const BRIEFING_KEY = ["monday-briefing"];

type BultenCopy = ReturnType<typeof useI18n>["t"]["bulten"];

/** The owner's answer to the week's proposed action: Yaptım / Ertele / Gerek yok. Shared by /bulten and /bu-hafta. */
export function BriefingAnswer({ briefing, copy }: Readonly<{ briefing: MondayBriefing; copy: BultenCopy }>) {
  const queryClient = useQueryClient();
  const can = useCan("edit"); // the answer is a writer's (POST /briefing/monday/respond): a read-only member is not shown buttons that 403
  const answer = useMutation({
    mutationFn: (response: BriefingResponse) =>
      respondToMondayBriefing(response, briefing.week_start, briefing.fingerprint),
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
  return (
    <Card className="space-y-3 p-5">
      <h2 className="tc-display m-0 text-[22px] leading-tight">{copy.answerTitle}</h2>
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
