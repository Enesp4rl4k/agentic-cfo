import { safeHref, type NoticeStatus, type NoticesState } from "./types";

export type NoticeEntry = { key: "privacy_notice" | "terms"; label: string; status: NoticeStatus };

/** A text nobody can open: no link the server published. It is never put in front of anyone to "accept". */
export function isUnpublished(status: NoticeStatus): boolean {
  return status.published === false || !safeHref(status.url);
}

export type NoticeDecision = {
  /** Published texts this person has not accepted: the only ones that are asked about. */
  ask: NoticeEntry[];
  /** Texts without a published version: said plainly, never asked about. */
  waiting: NoticeEntry[];
  /** The server closes acceptance for one of them (a production host with no published text): the app stays closed. */
  blocked: boolean;
};

/**
 * What the sign-in gate does with the server's notice state (`GET /privacy/notices`). Acceptance is evidence that a
 * person read a text, so it is asked only for a text that has a link. Without a published text there is nothing to
 * read: where the server allows the app to open (a non-production host) the person proceeds and is told that the
 * confirmation will be asked when the text is published; where it does not (production, #271) the app stays closed
 * and the screen says why. The server's rule is read here, never relaxed.
 */
export function decideNotices(notices: NoticesState, labels: { privacy: string; terms: string }): NoticeDecision {
  const entries: NoticeEntry[] = [
    { key: "privacy_notice", label: labels.privacy, status: notices.privacy_notice },
    { key: "terms", label: labels.terms, status: notices.terms },
  ];
  const pending = entries.filter((e) => e.status.must_accept);
  return {
    ask: pending.filter((e) => !isUnpublished(e.status)),
    waiting: pending.filter((e) => isUnpublished(e.status)),
    blocked: pending.some((e) => e.status.acceptable === false),
  };
}
