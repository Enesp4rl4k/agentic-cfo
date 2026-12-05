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
  onclose: ((e: { code: number; wasClean: boolean }) => void) | null = null;
  onerror: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  constructor(public url: string) {
    FakeSocket.all.push(this);
  }
  send() {}
  close() { this.readyState = 3; }
  open() { this.readyState = 1; this.onopen?.(); }
  closeWith(code: number, wasClean = true) { this.readyState = 3; this.onclose?.({ code, wasClean }); }
}

let n = 0;
beforeEach(() => {
  FakeSocket.all = [];
  n = 0;
  get.mockReset();
  get.mockResolvedValue({ data: {} });
  post.mockReset();
  post.mockImplementation(async () => ({ data: { data: { ticket: `t${++n}`, expires_in: 30 } } }));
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
