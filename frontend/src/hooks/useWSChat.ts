"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useSession } from "next-auth/react";
import type { ChatEvidenceMeta } from "@/components/ui/chat-evidence-chips";
import { explainRefusal, POLICY_CLOSE, type LiveRefusal } from "@/lib/liveRefusal";
import { fetchWsTicket, SESSION_EXPIRED, withTicket } from "@/lib/wsTicket";

// ── Types ─────────────────────────────────────────────────────────────────────

export type WSChatStatus = "idle" | "connecting" | "connected" | "streaming" | "done" | "error" | "closed";

export interface WSChatMessage {
  role:    "user" | "assistant";
  content: string;
  /** True while the assistant is still streaming tokens */
  streaming?: boolean;
  evidence?: ChatEvidenceMeta;
}

interface SendOptions {
  question: string;
  jobId?:   string | null;
  orgId?:   string | null;
}

interface UseWSChatOptions {
  /** Override the default WS URL. Defaults to auto-detect from window.location */
  url?: string;
  /** Called when a stream completes with the full response text */
  onDone?: (text: string) => void;
  /** Called on error */
  onError?: (msg: string) => void;
}

/** Thrown when a (re)connect's ticket is for another company than the conversation's socket was opened for. */
class OrgChangedError extends Error {}

// ── URL helper ────────────────────────────────────────────────────────────────

function buildWsUrl(path: string): string {
  if (typeof window === "undefined") return "";
  const proto  = window.location.protocol === "https:" ? "wss:" : "ws:";
  const apiBase = process.env.NEXT_PUBLIC_API_URL ?? "";
  if (apiBase) {
    // Strip http/https prefix, replace with ws/wss
    const base = apiBase.replace(/^https?:/, proto);
    return `${base}${path}`;
  }
  return `${proto}//${window.location.host}${path}`;
}

// ── Hook ──────────────────────────────────────────────────────────────────────

/**
 * useWSChat — token-level streaming chat over WebSocket.
 *
 * Usage:
 *   const { messages, status, send, clear } = useWSChat();
 *
 *   // Send a message
 *   send({ question: "Nakit pisti ne kadar?", jobId: activeJobId });
 *
 * DDIA principle: streaming pipeline — process tokens as they arrive,
 * never buffer the full response before rendering.
 */
export function useWSChat(options: UseWSChatOptions = {}) {
  // The socket refuses a connection without a one-time ticket. A browser cannot set an Authorization header on a
  // WebSocket and the session token must not ride in the URL (it would reach access logs), so every connect
  // first fetches a fresh ticket over an authenticated call. Here: only whether there is a session.
  const { data: session } = useSession();
  const signedIn = Boolean((session as { accessToken?: string } | null)?.accessToken);

  const wsRef     = useRef<WebSocket | null>(null);
  const pingRef   = useRef<ReturnType<typeof setInterval> | null>(null);
  const mountedRef = useRef(true);

  const [messages, setMessages] = useState<WSChatMessage[]>([]);
  const [status,   setStatus]   = useState<WSChatStatus>("idle");
  const [error,    setError]    = useState<string | null>(null);
  // The server closed the socket as "not allowed" (IP allow-list, removed membership): shown, never retried silently.
  const [refusal,  setRefusal]  = useState<LiveRefusal | null>(null);

  // The question the socket has not answered yet, and whether it was already sent again once.
  const pendingRef    = useRef<SendOptions | null>(null);
  // The company the conversation's socket was opened for (from its ticket). A later connect for another company is
  // refused: a question typed here is never sent into a different company's data.
  const convOrgRef    = useRef<string | null | undefined>(undefined);
  // The server said, explicitly, that this socket only ended because its access token ran out.
  const expiredRef    = useRef(false);
  const retriedRef    = useRef(false);
  const connectingRef = useRef<Promise<WebSocket> | null>(null);   // two quick sends share one connect
  const resendRef     = useRef<(o: SendOptions) => void>(() => {});

  const explain = useCallback(() => {
    void explainRefusal().then((sentence) => {
      if (mountedRef.current && sentence) setRefusal({ sentence });
    });
  }, []);

  // The server closes with 1008 for every "this socket may no longer talk": removal, a switch of company, IP list,
  // and an expired access token. Only the last says so, explicitly (error frame `code`, or the close reason); only
  // then is the unanswered question sent again, once, on a fresh ticket for the SAME company. Everything else is a
  // refusal and nothing is sent anywhere. Never inferred from a plain request: after a switch or a removal that
  // request succeeds, for the user's other company.
  const policyClosed = useCallback((reason: string) => {
    const pending = pendingRef.current;
    if ((expiredRef.current || reason === SESSION_EXPIRED) && pending && !retriedRef.current) {
      retriedRef.current = true;
      setRefusal(null);
      resendRef.current(pending);
      return;
    }
    explain();
  }, [explain]);

  // ── Cleanup ──────────────────────────────────────────────────────────────

  const cleanup = useCallback(() => {
    if (pingRef.current) {
      clearInterval(pingRef.current);
      pingRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.onclose   = null;
      wsRef.current.onerror   = null;
      wsRef.current.onmessage = null;
      if (wsRef.current.readyState === WebSocket.OPEN ||
          wsRef.current.readyState === WebSocket.CONNECTING) {
        wsRef.current.close(1000, "client disconnect");
      }
      wsRef.current = null;
    }
  }, []);

  // The session went away (signed out, refresh failed): the open socket must not outlive it.
  useEffect(() => {
    if (!signedIn) {
      cleanup();
      setStatus((s) => (s === "idle" ? s : "closed"));
    }
  }, [signedIn, cleanup]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cleanup();
    };
  }, [cleanup]);

  // ── Connect ───────────────────────────────────────────────────────────────

  const connect = useCallback(async (pageOrgId?: string | null): Promise<WebSocket> => {
    cleanup();
    const base = options.url ?? buildWsUrl("/api/v1/ws/chat");
    if (!base) throw new Error("No WS URL");
    if (!signedIn) throw new Error("Oturum bulunamadı");
    setStatus("connecting");
    // Fresh and single-use: never reused for a later reconnect. A 403 keeps its status for send().
    const issued = await fetchWsTicket("chat");
    if (!mountedRef.current) throw new Error("Bağlantı iptal edildi");
    // The company the page is showing must be the one the ticket (the user's company right now) is bound to: a stale
    // tab left on company B after the user switched to A elsewhere must not get a socket answering from A's data.
    // A page with no company (a job-only context passes none) has nothing to compare, so only then is this skipped.
    if (pageOrgId && issued.orgId !== pageOrgId) throw new OrgChangedError("Şirket değişti");
    if (convOrgRef.current !== undefined && convOrgRef.current !== issued.orgId) {
      throw new OrgChangedError("Şirket değişti");
    }
    convOrgRef.current = issued.orgId;
    const url = withTicket(base, issued.ticket);

    return new Promise((resolve, reject) => {
      const ws = new WebSocket(url);
      wsRef.current = ws;

      const timeout = setTimeout(() => {
        ws.close();
        reject(new Error("WebSocket connection timeout"));
      }, 10_000);

      ws.onopen = () => {
        clearTimeout(timeout);
        if (mountedRef.current) { setStatus("connected"); setRefusal(null); }

        // Keepalive ping every 25 seconds
        pingRef.current = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "ping" }));
          }
        }, 25_000);

        resolve(ws);
      };

      ws.onerror = () => {
        clearTimeout(timeout);
        reject(new Error("WebSocket connection failed"));
      };

      ws.onclose = (e) => {
        if (mountedRef.current) {
          setStatus(e.wasClean ? "closed" : "error");
          if (!e.wasClean) setError("Bağlantı kesildi");
          if (e.code === POLICY_CLOSE) {
            setRefusal({ sentence: null });
            policyClosed(e.reason ?? "");
          }
        }
        if (pingRef.current) clearInterval(pingRef.current);
      };
    });
  }, [cleanup, options.url, signedIn, policyClosed]);


  // ── Send ──────────────────────────────────────────────────────────────────

  const transmit = useCallback(async ({ question, jobId, orgId }: SendOptions) => {
    pendingRef.current = { question, jobId, orgId };
    expiredRef.current = false;
    setError(null);

    // Get or create WS connection (a second send while the first is still connecting shares that connect)
    let ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      try {
        connectingRef.current ??= connect(orgId).finally(() => { connectingRef.current = null; });
        ws = await connectingRef.current;
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Bağlantı hatası";
        setError(msg);
        setStatus("error");
        // A refusal before the handshake finishes has no close code (and a refused ticket call is a 403): ask the
        // server why. Nothing here retries by itself: the next attempt is the person's next message.
        if (err instanceof OrgChangedError) setRefusal({ sentence: null });   // the existing refusal notice
        else explain();
        pendingRef.current = null;
        options.onError?.(msg);
        return;
      }
    }

    // Append streaming assistant placeholder
    setMessages((prev) => [
      ...prev,
      { role: "assistant", content: "", streaming: true },
    ]);
    setStatus("streaming");

    // Send chat message
    ws.send(JSON.stringify({
      type:     "chat",
      question,
      job_id:   jobId  ?? undefined,
      org_id:   orgId  ?? undefined,
    }));

    // Handle incoming messages for this stream
    ws.onmessage = (event: MessageEvent) => {
      if (!mountedRef.current) return;
      try {
        const data = JSON.parse(event.data as string) as {
          type:       string;
          content?:   string;
          full_text?: string;
          message?:   string;
          code?:      string;
          evidence_found?: boolean;
          evidence_tx_count?: number;
          evidence_semantic_count?: number;
          evidence_retriever_version?: string;
          grounding_validated?: boolean;
        };

        switch (data.type) {
          case "token":
            pendingRef.current = null;   // the answer has started: nothing to send again
            // Append token to last assistant message
            setMessages((prev) => {
              const updated = [...prev];
              const last = updated[updated.length - 1];
              if (last?.role === "assistant") {
                updated[updated.length - 1] = {
                  ...last,
                  content:   last.content + (data.content ?? ""),
                  streaming: true,
                };
              }
              return updated;
            });
            break;

          case "done":
            pendingRef.current = null;
            // Finalise the streaming message
            setMessages((prev) => {
              const updated = [...prev];
              const last = updated[updated.length - 1];
              if (last?.role === "assistant") {
                updated[updated.length - 1] = {
                  ...last,
                  content:   data.full_text ?? last.content,
                  streaming: false,
                  evidence: {
                    evidence_found: data.evidence_found,
                    evidence_tx_count: data.evidence_tx_count,
                    evidence_semantic_count: data.evidence_semantic_count,
                    evidence_retriever_version: data.evidence_retriever_version,
                    grounding_validated: data.grounding_validated,
                  },
                };
              }
              return updated;
            });
            setStatus("done");
            options.onDone?.(data.full_text ?? "");
            // Ready for next message
            setTimeout(() => {
              if (mountedRef.current) setStatus("connected");
            }, 200);
            break;

          case "error":
            // Only the explicit expiry code keeps the question for one more try on a fresh ticket (the 1008 follows).
            if (data.code === SESSION_EXPIRED) expiredRef.current = true;
            else pendingRef.current = null;
            setMessages((prev) => {
              const updated = [...prev];
              const last = updated[updated.length - 1];
              if (last?.role === "assistant") {
                updated[updated.length - 1] = {
                  role:      "assistant",
                  content:   `[Hata: ${data.message ?? "Bilinmeyen hata"}]`,
                  streaming: false,
                };
              }
              return updated;
            });
            setStatus("error");
            setError(data.message ?? "Bilinmeyen hata");
            options.onError?.(data.message ?? "Bilinmeyen hata");
            break;

          case "status":
            // Optional: show status in UI (ignored here, caller can handle)
            break;

          case "pong":
            break;
        }
      } catch {
        // Ignore parse errors
      }
    };
  }, [connect, explain, options]);

  resendRef.current = (pending) => {
    // Drop the failed attempt's empty or error bubble, then send the same question on a fresh ticket.
    setMessages((prev) => {
      const last = prev[prev.length - 1];
      return last?.role === "assistant" && (last.content === "" || last.content.startsWith("[Hata:")) ? prev.slice(0, -1) : prev;
    });
    void transmit(pending);
  };

  const send = useCallback(async (opts: SendOptions) => {
    if (!opts.question.trim()) return;
    setMessages((prev) => [...prev, { role: "user", content: opts.question }]);
    retriedRef.current = false;
    await transmit(opts);
  }, [transmit]);

  // ── Clear ─────────────────────────────────────────────────────────────────

  const clear = useCallback(() => {
    convOrgRef.current = undefined;   // a new conversation may open for whichever company is current
    setMessages([]);
    setStatus(wsRef.current?.readyState === WebSocket.OPEN ? "connected" : "idle");
    setError(null);
  }, []);

  // ── Disconnect ────────────────────────────────────────────────────────────

  const disconnect = useCallback(() => {
    cleanup();
    convOrgRef.current = undefined;
    if (mountedRef.current) setStatus("closed");
  }, [cleanup]);

  return {
    messages,
    status,
    error,
    refusal,
    isStreaming: status === "streaming",
    isConnected: status === "connected" || status === "streaming" || status === "done",
    send,
    clear,
    disconnect,
  };
}
