import { apiClient } from "@/lib/api/client";

/**
 * A one-time ticket to open a WebSocket.
 *
 * A browser cannot set an Authorization header on a WebSocket, and the session token must not travel in the
 * URL (the proxy's access log records the URI; browser history and intermediaries keep it). The ticket is
 * asked for over a normal authenticated call, is good for a few seconds and for one connection, and is the
 * only credential in the socket URL. Ask for a fresh one on EVERY connect, reconnects included: a spent
 * ticket is refused.
 *
 * The thrown error keeps `status` (apiClient): 403 is "not allowed" (see liveRefusal), anything else is
 * a failure to retry with backoff.
 */
export type WsChannel = "alerts" | "chat";

/** Wait at least this long before asking again after the ticket call failed (do not hammer the server). */
export const TICKET_RETRY_FLOOR_MS = 5_000;

/** The close reason / error code with which the server marks a session that only ran out of time. */
export const SESSION_EXPIRED = "session_expired";

export interface WsTicket {
  ticket: string;
  /** The company the ticket, and so the socket, is bound to (the user's company right now); null for none. */
  orgId: string | null;
}

export async function fetchWsTicket(channel: WsChannel): Promise<WsTicket> {
  const res = await apiClient.post("/ws/ticket", { channel });
  const data = (res?.data as { data?: { ticket?: string; org_id?: string | null } } | undefined)?.data;
  if (!data?.ticket) throw new Error("WebSocket ticket missing");
  return { ticket: data.ticket, orgId: data.org_id ?? null };
}

/** `url` with `ticket` as its query parameter (appended to an existing query when there is one). */
export function withTicket(url: string, ticket: string): string {
  return `${url}${url.includes("?") ? "&" : "?"}ticket=${encodeURIComponent(ticket)}`;
}
