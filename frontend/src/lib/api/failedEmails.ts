import { apiClient } from "@/lib/api/client";

// E-mails of the company that could not be delivered, and the retry of one (backend app/api/notifications.py,
// services/failed_email.py). Owner and admin only. No body and no raw error text: the reason is in words.

export interface FailedEmailReason {
  code: string;
  tr?: string;
  en?: string;
}

export interface FailedEmail {
  id: string;
  recipient: string;
  subject: string;
  kind: string;
  /** "failed": given up, a person may retry. "retrying": the system will try again by itself. */
  state: "failed" | "retrying";
  attempts: number;
  last_failure: FailedEmailReason | null;
  next_attempt_at: string | null;
  created_at: string;
  can_retry: boolean;
}

type Envelope<T> = { data: T; error: string | null };

export async function getFailedEmails(): Promise<FailedEmail[]> {
  const res = await apiClient.get<Envelope<{ emails: FailedEmail[] }>>("/notifications/failed-emails");
  return res.data.data.emails;
}

export async function retryFailedEmail(id: string): Promise<{ status: string }> {
  const res = await apiClient.post<Envelope<{ status: string }>>(
    `/notifications/failed-emails/${encodeURIComponent(id)}/retry`,
  );
  return res.data.data;
}
