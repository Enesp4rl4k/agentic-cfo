/**
 * The sockets authenticate with a one-time ticket, never with the session token: the URL carries only
 * `?ticket=`, a fresh ticket is fetched for every connect and reconnect, and a failing ticket call backs off.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/lib/api/client", () => ({
  apiClient: { get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) },
}));

import { useAlertWebSocket } from "@/hooks/useAlertWebSocket";
import { useWSChat } from "@/hooks/useWSChat";
import { withTicket } from "@/lib/wsTicket";

class FakeSocket {
  static all: FakeSocket[] = [];
  static OPEN = 1;
  static CONNECTING = 0;
  readyState = 0;
  onopen: (() => void) | null = null;
  onclose: ((e: { code: number; wasClean: boolean; reason: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  constructor(public url: string) {
    FakeSocket.all.push(this);
  }
  sent: string[] = [];
  send(d: string) { this.sent.push(d); }
  close() { this.readyState = 3; }
  open() { this.readyState = 1; this.onopen?.(); }
  closeWith(code: number, wasClean = true, reason = "") { this.readyState = 3; this.onclose?.({ code, wasClean, reason }); }
}

let n = 0;
let ticketOrg: string | null = "org1";   // the company the next tickets are bound to
beforeEach(() => {
  ticketOrg = "org1";
  FakeSocket.all = [];
  n = 0;
  get.mockReset();
  get.mockResolvedValue({ data: {} });
  post.mockReset();
  post.mockImplementation(async () => ({ data: { data: { ticket: `t${++n}`, expires_in: 30, org_id: ticketOrg } } }));
  vi.stubGlobal("WebSocket", FakeSocket);
});
afterEach(() => vi.unstubAllGlobals());

describe("withTicket", () => {
  it("adds the ticket as the only credential, encoded", () => {
    expect(withTicket("wss://h/api/v1/ws/chat", "a b")).toBe("wss://h/api/v1/ws/chat?ticket=a%20b");
    expect(withTicket("wss://h/x?y=1", "t")).toBe("wss://h/x?y=1&ticket=t");
  });
});

describe("the alerts socket", () => {
  it("opens with a ticket in the URL and never the session token", async () => {
    renderHook(() => useAlertWebSocket("org1"));
    await waitFor(() => expect(FakeSocket.all).toHaveLength(1));
    expect(post).toHaveBeenCalledWith("/ws/ticket", { channel: "alerts" });
    const url = FakeSocket.all[0].url;
    expect(url).toContain("/ws/alerts/org1?ticket=t1");
    expect(url).not.toContain("token=");
    expect(url).not.toContain("tok"); // the mocked session's access token
  });

  it("fetches a fresh ticket on every reconnect", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      renderHook(() => useAlertWebSocket("org1"));
      await waitFor(() => expect(FakeSocket.all).toHaveLength(1));
      act(() => FakeSocket.all[0].closeWith(1006, false));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(2_000);
      });
      await waitFor(() => expect(FakeSocket.all).toHaveLength(2));
      expect(post).toHaveBeenCalledTimes(2);
      expect(FakeSocket.all[0].url).toContain("ticket=t1");
      expect(FakeSocket.all[1].url).toContain("ticket=t2");
    } finally {
      vi.useRealTimers();
    }
  });

  it("backs off when the ticket call fails instead of hammering, and opens no socket meanwhile", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      post.mockRejectedValue(Object.assign(new Error("boom"), { status: 500 }));
      const { result } = renderHook(() => useAlertWebSocket("org1"));
      await waitFor(() => expect(post).toHaveBeenCalledTimes(1));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(4_000);
      });
      expect(post).toHaveBeenCalledTimes(1); // floor: nothing within 5 s
      await act(async () => {
        await vi.advanceTimersByTimeAsync(2_000);
      });
      expect(post).toHaveBeenCalledTimes(2);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(60_000);
      });
      expect(post.mock.calls.length).toBeLessThanOrEqual(9); // growing delays, not a tight loop
      expect(FakeSocket.all).toHaveLength(0);
      expect(result.current.status).toBe("error");
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not retry a refused (403) ticket call", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      post.mockRejectedValue(Object.assign(new Error("Erişim kısıtlı"), { status: 403 }));
      get.mockRejectedValue(Object.assign(new Error("Erişim kısıtlı"), { status: 403 }));
      const { result } = renderHook(() => useAlertWebSocket("org1"));
      await waitFor(() => expect(result.current.refusal?.sentence).toBe("Erişim kısıtlı"));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(120_000);
      });
      expect(post).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("the chat socket", () => {
  it("opens with a ticket, and asks for a new one when it connects again", async () => {
    const { result } = renderHook(() => useWSChat());
    let first: Promise<void>;
    act(() => {
      first = result.current.send({ question: "Nakit?" });
    });
    await waitFor(() => expect(FakeSocket.all).toHaveLength(1));
    await act(async () => {
      FakeSocket.all[0].open();
      await first;
    });
    expect(post).toHaveBeenCalledWith("/ws/ticket", { channel: "chat" });
    expect(FakeSocket.all[0].url).toMatch(/\/ws\/chat\?ticket=t1$/);
    expect(FakeSocket.all[0].url).not.toContain("token=");

    act(() => FakeSocket.all[0].closeWith(1006, false));
    let second: Promise<void>;
    act(() => {
      second = result.current.send({ question: "Peki ya borç?" });
    });
    await waitFor(() => expect(FakeSocket.all).toHaveLength(2));
    await act(async () => {
      FakeSocket.all[1].open();
      await second;
    });
    expect(FakeSocket.all[1].url).toMatch(/\/ws\/chat\?ticket=t2$/);
  });

  it("opens no socket when the ticket call fails, and says so", async () => {
    post.mockRejectedValue(new Error("boom"));
    const { result } = renderHook(() => useWSChat());
    await act(async () => {
      await result.current.send({ question: "Nakit?" });
    });
    expect(FakeSocket.all).toHaveLength(0);
    expect(result.current.error).toBe("boom");
  });
});

const EXPIRED = JSON.stringify({ type: "error", message: "Oturum bu şirket için artık geçerli değil.", code: "session_expired" });
const GENERIC = JSON.stringify({ type: "error", message: "Oturum bu şirket için artık geçerli değil." });

describe("alerts after the server ends the feed", () => {
  it("reconnects on a fresh ticket only when the close reason says the session expired, at most three times in a row", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const { result } = renderHook(() => useAlertWebSocket("org1"));
      await waitFor(() => expect(FakeSocket.all).toHaveLength(1));
      act(() => FakeSocket.all[0].open());
      act(() => FakeSocket.all[0].onmessage?.({ data: JSON.stringify({ type: "connected" }) }));
      act(() => FakeSocket.all[0].closeWith(1008, true, "session_expired"));
      await act(async () => { await vi.advanceTimersByTimeAsync(3_000); });
      await waitFor(() => expect(FakeSocket.all).toHaveLength(2));
      expect(FakeSocket.all[1].url).toContain("ticket=t2");
      expect(result.current.refusal).toBeNull();

      for (let i = 0; i < 6; i++) {
        const sock = FakeSocket.all[FakeSocket.all.length - 1];
        act(() => sock.closeWith(1008, true, "session_expired"));
        await act(async () => { await vi.advanceTimersByTimeAsync(40_000); });
      }
      expect(FakeSocket.all.length).toBeLessThanOrEqual(5);
      expect(result.current.refusal).not.toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not reconnect after a 1008 without the expiry reason (switch, removal), although a plain request succeeds", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const { result } = renderHook(() => useAlertWebSocket("org1"));
      await waitFor(() => expect(FakeSocket.all).toHaveLength(1));
      act(() => FakeSocket.all[0].open());
      act(() => FakeSocket.all[0].closeWith(1008));
      await act(async () => { await vi.advanceTimersByTimeAsync(120_000); });
      expect(FakeSocket.all).toHaveLength(1);
      expect(post).toHaveBeenCalledTimes(1);
      expect(result.current.refusal).not.toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not connect to a company URL the ticket is not for, and does not retry", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      ticketOrg = "org2";   // the user was switched to another company
      const { result } = renderHook(() => useAlertWebSocket("org1"));
      await waitFor(() => expect(result.current.refusal).not.toBeNull());
      await act(async () => { await vi.advanceTimersByTimeAsync(120_000); });
      expect(FakeSocket.all).toHaveLength(0);
      expect(post).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("stops after a bounded number of failed connects with no close code (a refusal before accept is a bare 1006)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      renderHook(() => useAlertWebSocket("org1"));
      for (let i = 0; i < 20; i++) {
        await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
        const sock = FakeSocket.all[FakeSocket.all.length - 1];
        if (sock && sock.readyState === 0) act(() => sock.closeWith(1006, false));
      }
      await act(async () => { await vi.advanceTimersByTimeAsync(300_000); });
      const sockets = FakeSocket.all.length;
      expect(sockets).toBeGreaterThan(1);
      expect(sockets).toBeLessThanOrEqual(10);
      await act(async () => { await vi.advanceTimersByTimeAsync(300_000); });
      expect(FakeSocket.all.length).toBe(sockets);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("chat after the server closes the socket (1008)", () => {
  async function openWithQuestion() {
    const hook = renderHook(() => useWSChat());
    let first: Promise<void>;
    act(() => { first = hook.result.current.send({ question: "Nakit?" }); });
    await waitFor(() => expect(FakeSocket.all).toHaveLength(1));
    await act(async () => { FakeSocket.all[0].open(); await first; });
    expect(JSON.parse(FakeSocket.all[0].sent[0]).question).toBe("Nakit?");
    return hook;
  }

  it("explicit expiry, same company: sends the question again once on a fresh ticket, with no duplicate in the history", async () => {
    const { result } = await openWithQuestion();
    act(() => FakeSocket.all[0].onmessage?.({ data: EXPIRED }));
    act(() => FakeSocket.all[0].closeWith(1008, true, "session_expired"));
    await waitFor(() => expect(FakeSocket.all).toHaveLength(2));
    await act(async () => { FakeSocket.all[1].open(); });
    expect(FakeSocket.all[1].url).toMatch(/ticket=t2$/);
    await waitFor(() => expect(FakeSocket.all[1].sent).toHaveLength(1));
    expect(JSON.parse(FakeSocket.all[1].sent[0]).question).toBe("Nakit?");
    expect(result.current.messages.filter((m) => m.role === "user")).toHaveLength(1);
    expect(result.current.messages.some((m) => m.content.startsWith("[Hata:"))).toBe(false);
    expect(result.current.refusal).toBeNull();
  });

  it("explicit expiry but the new ticket is for another company: nothing is sent, the refusal notice shows", async () => {
    const { result } = await openWithQuestion();
    ticketOrg = "org2";   // switched meanwhile
    act(() => FakeSocket.all[0].onmessage?.({ data: EXPIRED }));
    act(() => FakeSocket.all[0].closeWith(1008, true, "session_expired"));
    await waitFor(() => expect(post).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(result.current.refusal).not.toBeNull());
    expect(FakeSocket.all).toHaveLength(1);   // no new socket, so the question went nowhere
    expect(result.current.refusal?.sentence).toBeNull();
  });

  it.each([["company switch", true], ["member removal, the error frame lost", false]])(
    "no expiry code (%s) and a plain request succeeds for the user's other company: no resend, notice shown",
    async (_name, withFrame) => {
      const { result } = await openWithQuestion();
      get.mockResolvedValue({ data: {} });   // /org/me answers 200 (another company now)
      ticketOrg = "org2";
      if (withFrame) act(() => FakeSocket.all[0].onmessage?.({ data: GENERIC }));
      act(() => FakeSocket.all[0].closeWith(1008));
      await waitFor(() => expect(get).toHaveBeenCalled());
      expect(result.current.refusal).not.toBeNull();
      expect(post).toHaveBeenCalledTimes(1);   // no new ticket: the question is not sent again
      expect(FakeSocket.all).toHaveLength(1);
    },
  );

  it("refuses to send on a later reconnect when the new ticket is for another company", async () => {
    const { result } = await openWithQuestion();
    act(() => FakeSocket.all[0].closeWith(1006, false));
    ticketOrg = "org2";
    await act(async () => { await result.current.send({ question: "Peki?" }); });
    expect(FakeSocket.all).toHaveLength(1);
    expect(result.current.refusal).not.toBeNull();
  });

  it("first connect from a stale tab: the ticket is for another company than the page shows, so nothing is sent", async () => {
    ticketOrg = "org2";   // the user switched to org2 in another tab; this page still shows org1
    const { result } = renderHook(() => useWSChat());
    await act(async () => { await result.current.send({ question: "Nakit?", orgId: "org1" }); });
    expect(post).toHaveBeenCalledTimes(1);
    expect(FakeSocket.all).toHaveLength(0);
    expect(result.current.refusal).not.toBeNull();
  });

  it("the same after clear(): a new conversation still must match the company the page shows", async () => {
    const { result } = renderHook(() => useWSChat());
    let first: Promise<void>;
    act(() => { first = result.current.send({ question: "Nakit?", orgId: "org1" }); });
    await waitFor(() => expect(FakeSocket.all).toHaveLength(1));
    await act(async () => { FakeSocket.all[0].open(); await first; });
    act(() => result.current.clear());
    act(() => FakeSocket.all[0].closeWith(1006, false));
    ticketOrg = "org2";
    await act(async () => { await result.current.send({ question: "Peki?", orgId: "org1" }); });
    expect(FakeSocket.all).toHaveLength(1);
    expect(result.current.refusal).not.toBeNull();
  });

  it("a page with no company (job-only context) has nothing to compare and connects", async () => {
    const { result } = renderHook(() => useWSChat());
    act(() => { void result.current.send({ question: "Nakit?", jobId: "j1" }); });
    await waitFor(() => expect(FakeSocket.all).toHaveLength(1));
    expect(result.current.refusal).toBeNull();
  });

  it("two quick sends open one socket and ask for one ticket", async () => {
    const { result } = renderHook(() => useWSChat());
    let a: Promise<void>, b: Promise<void>;
    act(() => {
      a = result.current.send({ question: "bir" });
      b = result.current.send({ question: "iki" });
    });
    await waitFor(() => expect(FakeSocket.all).toHaveLength(1));
    await act(async () => { FakeSocket.all[0].open(); await Promise.all([a, b]); });
    expect(FakeSocket.all).toHaveLength(1);
    expect(post).toHaveBeenCalledTimes(1);
  });
});
