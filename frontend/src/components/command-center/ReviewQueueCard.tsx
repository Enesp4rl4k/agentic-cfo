"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ShieldAlert, TriangleAlert, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/hooks/useI18n";
import { approveHeldJob, getReviewQueue, rejectHeldJob } from "@/lib/api/agentReview";

const QUEUE_KEY = ["agent-review-queue"];

/** Role results waiting for the owner. Renders nothing while the queue is empty. */
export function ReviewQueueCard() {
  const { t } = useI18n();
  const copy = t.reviewQueue;
  const queryClient = useQueryClient();
  const { data: queue } = useQuery({ queryKey: QUEUE_KEY, queryFn: getReviewQueue, retryOnMount: false });

  const decide = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) =>
      approve ? approveHeldJob(id) : rejectHeldJob(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: QUEUE_KEY }),
  });

  // A result held because a step of the system failed is not a question: the person cannot judge a technical
  // step, so it gets a plain status and the two things they can do, never approve / reject.
  const technical = queue?.filter((job) => job.technical).length ?? 0;
  const asked = queue?.filter((job) => !job.technical) ?? [];
  if (!queue?.length) return null;
  // Name the step that broke when the backend says which: "Nakit akışı tamamlanamadı" tells the owner what to look at.
  const stepNames = [
    ...new Set(
      (queue ?? []).filter((job) => job.technical).flatMap((job) => job.failed_steps ?? []).map((s) => copy.technicalSteps[s]).filter(Boolean),
    ),
  ];
  const statusText = stepNames.length ? copy.technicalStatusNamed.replace("{steps}", stepNames.join(", ")) : copy.technicalStatus;
  const status = technical > 0 && (
    <output className="m-0 flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground" data-testid="technical-status">
      <TriangleAlert className="h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
      <span>{statusText}</span>
      <Link href="/baglan" className="inline-flex min-h-[44px] items-center font-medium text-primary underline-offset-4 hover:underline">
        {copy.technicalAction}
      </Link>
    </output>
  );
  if (asked.length === 0) return status || null;

  return (
    <>
    {status}
    <Card className="space-y-3 border-warning/40 p-4">
      <div>
        <p className="flex items-center gap-2 text-sm font-semibold">
          <ShieldAlert className="h-4 w-4 text-warning" aria-hidden="true" />
          {copy.title.replace("{n}", String(asked.length))}
        </p>
        <p className="mt-0.5 text-xs text-muted-foreground">{copy.body}</p>
      </div>
      <ul className="space-y-2">
        {asked.map((job) => (
          <li
            key={job.id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border p-3"
          >
            <div className="min-w-0">
              <p className="text-sm font-medium uppercase">{job.agent_type}</p>
              <p className="text-xs font-medium text-foreground" data-testid="review-source-file">
                {job.source_file ? copy.fileLabel.replace("{file}", job.source_file) : copy.noFile}
              </p>
              {job.gate?.reasons.map((reason) => (
                <p key={reason} className="text-xs text-muted-foreground">{reason}</p>
              ))}
              <p className="text-xs text-muted-foreground">{copy.approveEffect}</p>
            </div>
            <div className="flex shrink-0 gap-2">
              <Button
                size="sm"
                className="gap-1.5"
                disabled={decide.isPending}
                aria-label={job.source_file ? copy.approveNamed.replace("{file}", job.source_file) : undefined}
                onClick={() => decide.mutate({ id: job.id, approve: true })}
              >
                <Check className="h-4 w-4" aria-hidden="true" />
                {copy.approve}
              </Button>
              <Button
                size="sm"
                variant="outline"
                className="gap-1.5"
                disabled={decide.isPending}
                onClick={() => decide.mutate({ id: job.id, approve: false })}
              >
                <X className="h-4 w-4" aria-hidden="true" />
                {copy.reject}
              </Button>
            </div>
          </li>
        ))}
      </ul>
      {decide.isError && <p className="text-xs text-destructive">{copy.ownerOnly}</p>}
    </Card>
    </>
  );
}
