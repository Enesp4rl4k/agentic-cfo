"use client";

/**
 * useAlertWebSocket — Real-time org-scoped WebSocket alert hook (Sprint M1)
 *
 * Connects to ws://api/v1/ws/alerts/{orgId}?ticket={one-time ticket}
 * (the ticket comes from POST /ws/ticket; the session token never goes in a URL)
 * Receives: new_alert | alert_acknowledged | heartbeat | connected
 * Sends:    ack { type: "ack", alert_id } | ping
 *
 * Features:
 *  - Exponential backoff reconnect: 1s → 2s → 4s → 8s → 16s → max 30s, with a fresh ticket on every attempt
 *  - Heartbeat ping every 20s (server sends, client just monitors)
 *  - Alert ring buffer: max 50, oldest dropped on overflow
 *  - unreadCount: increments on new_alert, resets on acknowledgeAlert
 *  - Automatic cleanup on unmount
 *
 * Usage:
 *   const { alerts, unreadCount, status, acknowledgeAlert } = useAlertWebSocket(orgId);
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { useSession } from "next-auth/react";
import { explainRefusal, POLICY_CLOSE, type LiveRefusal } from "@/lib/liveRefusal";
import { fetchWsTicket, SESSION_EXPIRED, TICKET_RETRY_FLOOR_MS, withTicket } from "@/lib/wsTicket";

// ── Types ──────────────────────────────────────────────────────────────────────

export type WSAlertStatus = "idle" | "connecting" | "connected" | "error" | "closed";

export interface AlertMessage {
  id:              string;
  message:         string;
  severity:        "critical" | "high" | "warning" | "info";
  source?:         string;
  acknowledged?:   boolean;
  acknowledged_by?: string;
  ts:              string;
}

interface WSMessage {
  type:            string;
  alert?:          AlertMessage;
  alert_id?:       string;
  by?:             string;
  ts?:             string;
  org_id?:         string;
  message?:        string;
}

interface UseAlertWebSocketReturn {
  status:           WSAlertStatus;
  alerts:           AlertMessage[];    // ring buffer, max 50
  unreadCount:      number;
  acknowledgeAlert: (alertId: string) => void;
  clearAll:         () => void;
  /** The server closed the feed as "not allowed" (IP allow-list, removed membership); the hook stops retrying. */
  refusal:          LiveRefusal | null;
}

// ── Constants ─────────────────────────────────────────────────────────────────

const MAX_ALERTS    = 50;
const MAX_BACKOFF   = 30_000;   // 30s max reconnect delay
const INITIAL_DELAY = 1_000;    // 1s initial backoff
const MAX_POLICY_RETRIES = 3;   // consecutive reconnects after a session-expired close
const MAX_FAILED_CONNECTS = 8;  // consecutive failed connects, whatever the close code; then it stops until remount

function getWsBase(): string {
  if (typeof window === "undefined") return "";
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const host  = process.env.NEXT_PUBLIC_API_URL?.replace(/^https?:\/\//, "") ||
                window.location.host;
  return `${proto}//${host}/api/v1`;
}

// ── Hook ───────────────────────────────────────────────────────────────────────

export function useAlertWebSocket(orgId: string | null | undefined): UseAlertWebSocketReturn {
  const { data: session } = useSession();
  // Only whether there is a session: the token itself is never put in the socket URL (a ticket is).
  const signedIn = Boolean((session as { accessToken?: string } | null)?.accessToken);

  const [status, setStatus]       = useState<WSAlertStatus>("idle");
  const [alerts, setAlerts]       = useState<AlertMessage[]>([]);
  const [unreadCount, setUnread]  = useState(0);
  const [refusal, setRefusal]     = useState<LiveRefusal | null>(null);

  const wsRef         = useRef<WebSocket | null>(null);
  const retryCount    = useRef(0);
  const retryTimer    = useRef<NodeJS.Timeout | null>(null);
  const mountedRef    = useRef(true);
  const policyRetries = useRef(0);
  const failedConnects = useRef(0);
  const attemptRef    = useRef(0);   // a newer connect() supersedes one still waiting for its ticket
  const connectRef    = useRef<() => void>(() => {});

  const cleanup = useCallback(() => {
    if (retryTimer.current) {
      clearTimeout(retryTimer.current);
      retryTimer.current = null;
    }
    if (wsRef.current) {
      wsRef.current.onclose   = null;
      wsRef.current.onerror   = null;
      wsRef.current.onmessage = null;
      wsRef.current.onopen    = null;
      if (wsRef.current.readyState === WebSocket.OPEN ||
          wsRef.current.readyState === WebSocket.CONNECTING) {
        wsRef.current.close(1000, "component unmounting");
      }
      wsRef.current = null;
    }
  }, []);

  const scheduleRetry = useCallback((floorMs = 0) => {
    // A pre-accept refusal reaches the browser as a bare 1006, so the close code cannot be what stops the loop.
    failedConnects.current += 1;
    if (failedConnects.current > MAX_FAILED_CONNECTS) return;
    const delay = Math.max(
      Math.min(INITIAL_DELAY * Math.pow(2, retryCount.current), MAX_BACKOFF),
      floorMs,
    );
    retryCount.current += 1;
    if (retryTimer.current) clearTimeout(retryTimer.current);
    retryTimer.current = setTimeout(() => {
      if (mountedRef.current) connectRef.current();
    }, delay);
  }, []);

  const connect = useCallback(async () => {
    if (!orgId || !mountedRef.current) return;

    const base = getWsBase();
    if (!base) return;

    cleanup();
    const attempt = ++attemptRef.current;
    setStatus("connecting");

    // A fresh one-time ticket for every connect, reconnects included.
    let ticket: string;
    try {
      const issued = await fetchWsTicket("alerts");
      ticket = issued.ticket;
      // The ticket is bound to the company the user acts in NOW. If that is not the one this page is for (switched
      // or removed meanwhile), do not connect and do not retry: show the refusal notice.
      if ((issued.orgId ?? null) !== orgId) {
        if (mountedRef.current && attempt === attemptRef.current) {
          setStatus("error");
          setRefusal({ sentence: null });
        }
        return;
      }
    } catch (e) {
      if (!mountedRef.current || attempt !== attemptRef.current) return;
      setStatus("error");
      if ((e as { status?: number } | null)?.status === 403) {
        // Not allowed (IP allow-list, removed membership): say why, do not retry.
        setRefusal({ sentence: null });
        void explainRefusal().then((sentence) => {
          if (mountedRef.current && sentence) setRefusal({ sentence });
        });
        return;
      }
      scheduleRetry(TICKET_RETRY_FLOOR_MS);   // auth/network failure: back off, never hammer
      return;
    }
    if (!mountedRef.current || attempt !== attemptRef.current) return;

    const ws = new WebSocket(withTicket(`${base}/ws/alerts/${orgId}`, ticket));
    wsRef.current = ws;

    ws.onopen = () => {
      if (!mountedRef.current) return;
      retryCount.current = 0;
      setRefusal(null);
      setStatus("connected");
    };

    ws.onmessage = (event) => {
      if (!mountedRef.current) return;
      try {
        const msg: WSMessage = JSON.parse(event.data as string);

        if (msg.type === "connected") {   // the feed was accepted: failures and expiries start counting afresh
          policyRetries.current = 0;
          failedConnects.current = 0;
        }

        if (msg.type === "new_alert" && msg.alert) {
          setAlerts((prev) => {
            const next = [msg.alert!, ...prev];
            return next.slice(0, MAX_ALERTS);  // ring buffer
          });
          setUnread((n) => n + 1);
        }

        if (msg.type === "alert_acknowledged" && msg.alert_id) {
          setAlerts((prev) =>
            prev.map((a) =>
              a.id === msg.alert_id
                ? { ...a, acknowledged: true, acknowledged_by: msg.by }
                : a
            )
          );
        }

        // heartbeat / connected: no-op (server manages keepalive)

      } catch {
        // Ignore malformed messages
      }
    };

    ws.onclose = (event) => {
      if (!mountedRef.current) return;
      setStatus(event.wasClean ? "closed" : "error");

      // 1008: the server will not talk to this person (IP allow-list, membership). Retrying cannot help and
      // would hammer the server; say why instead. The close frame has no reason, so the server is asked.
      if (event.code === POLICY_CLOSE) {
        setRefusal({ sentence: null });
        // Only the server's explicit "session expired" close reason means "ask for a fresh ticket and reconnect"
        // (at most MAX_POLICY_RETRIES in a row, reset once a feed is accepted). Any other 1008 (switch, removal, IP
        // list) is a refusal: nothing is retried, and the server's own sentence is shown when it gives one.
        if (event.reason === SESSION_EXPIRED && policyRetries.current < MAX_POLICY_RETRIES) {
          policyRetries.current += 1;
          setRefusal(null);
          scheduleRetry(TICKET_RETRY_FLOOR_MS / 5);
          return;
        }
        void explainRefusal().then((sentence) => {
          if (mountedRef.current && sentence) setRefusal({ sentence });
        });
        return;
      }

      // Don't reconnect on clean close
      if (event.wasClean || event.code === 4001) return;

      // An abnormal close before the handshake finished is how a refused connect looks to a browser (no code):
      // if a plain request is refused too, this is a refusal and not a network blip, so stop retrying.
      void explainRefusal().then((sentence) => {
        if (!mountedRef.current || !sentence) return;
        if (retryTimer.current) clearTimeout(retryTimer.current);
        retryTimer.current = null;
        setRefusal({ sentence });
      });

      scheduleRetry();
    };

    ws.onerror = () => {
      if (!mountedRef.current) return;
      setStatus("error");
    };
  }, [orgId, cleanup, scheduleRetry]);


  connectRef.current = () => { void connect(); };

  // Connect on mount / orgId change
  useEffect(() => {
    mountedRef.current = true;

    if (orgId && signedIn) {
      void connect();
    }

    return () => {
      mountedRef.current = false;
      attemptRef.current += 1;
      cleanup();
    };
  }, [orgId, signedIn, connect, cleanup]);

  const acknowledgeAlert = useCallback((alertId: string) => {
    // Optimistic update
    setAlerts((prev) =>
      prev.map((a) => (a.id === alertId ? { ...a, acknowledged: true } : a))
    );
    setUnread((n) => Math.max(0, n - 1));

    // Send ack over WS so other users see it in real-time
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "ack", alert_id: alertId }));
    }
  }, []);

  const clearAll = useCallback(() => {
    setAlerts([]);
    setUnread(0);
  }, []);

  return { status, alerts, unreadCount, acknowledgeAlert, clearAll, refusal };
}
