"use client";

import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";
import { usePlan } from "@/hooks/usePlan";
import { APP_HOME } from "@/lib/routes";

/** Plans that are bought, as opposed to the free one and the pilot grant (an operator's gift, no payment). */
const PAID_PLANS = new Set(["starter", "pro", "enterprise"]);

/**
 * Where a checkout would send someone back to. It says only what the company's own subscription record says (the
 * same one `/billing` reads): the address (`?plan=pro`) is typed by anyone and is never read, so nobody is told a
 * payment completed that did not.
 */
export default function BillingSuccessPage() {
  const { t } = useI18n();
  const copy = t.billingSuccess;
  const { loading, plan, planName } = usePlan();

  if (loading) return <main className="mx-auto max-w-lg p-8" aria-busy="true" />;

  const name = planName ?? plan ?? "";
  const [title, body] = !plan
    ? [copy.titleUnknown, copy.bodyUnknown]
    : PAID_PLANS.has(plan)
      ? [copy.titlePaid.replace("{plan}", name), copy.bodyPaid.replace("{plan}", name)]
      : [copy.titleNone, copy.bodyNone.replace("{plan}", name)];

  return (
    <main className="mx-auto max-w-lg space-y-6 p-8 text-center" data-testid="billing-success">
      <h1 className="text-2xl font-bold">{title}</h1>
      <p className="text-muted-foreground">{body}</p>
      <div className="flex justify-center gap-3">
        <Link href="/billing" className="rounded-lg border border-border px-4 py-2 text-sm hover:bg-muted">
          {copy.back}
        </Link>
        <Link href={APP_HOME} className="rounded-lg bg-primary px-4 py-2 text-sm text-primary-foreground">
          {copy.open}
        </Link>
      </div>
    </main>
  );
}
