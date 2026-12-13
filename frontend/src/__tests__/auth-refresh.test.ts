import { describe, expect, it, vi } from "vitest";
import type { JWT } from "next-auth/jwt";
import { REFRESH_FAILED, REFRESH_MARGIN_MS, REFRESH_RETRYING, freshToken, tokenExpiry } from "@/lib/authRefresh";

// The backend's access token lives 30 minutes, the session 7 days, and nothing
// called /auth/refresh: half an hour after signing in, the next request was a
// 401 and a trip to the login page.

const API = "http://api.test";

function jwtExpiringAt(ms: number): string {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");
  return `${b64({ alg: "HS256" })}.${b64({ sub: "u1", exp: Math.floor(ms / 1000) })}.sig`;
}

function token(expiresAt: number, over: Partial<JWT> = {}): JWT {
  return {
    userId: "u1", role: "analyst", orgId: "o1",
    accessToken: jwtExpiringAt(expiresAt), refreshToken: "refresh-1", ...over,
  } as JWT;
}

const NOW = 1_800_000_000_000;

describe("freshToken", () => {
  it("reads a JWT's expiry", () => {
    expect(tokenExpiry(jwtExpiringAt(NOW))).toBe(NOW);
    expect(tokenExpiry("not-a-jwt")).toBeNull();
  });

  it("leaves a token with time to spare alone", async () => {
    const fetchImpl = vi.fn();
    const t = token(NOW + 10 * 60_000);
    expect(await freshToken(t, { apiBase: API, now: NOW, fetchImpl })).toBe(t);
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it("trades the refresh token shortly before expiry", async () => {
    const fetchImpl = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ data: { access_token: "new-access" } }) });
    const out = await freshToken(token(NOW + REFRESH_MARGIN_MS - 1), { apiBase: API, now: NOW, fetchImpl });
    expect(fetchImpl).toHaveBeenCalledWith(`${API}/api/v1/auth/refresh`, expect.objectContaining({
      method: "POST", body: JSON.stringify({ refresh_token: "refresh-1" }),
    }));
    expect(out.accessToken).toBe("new-access");
    expect(out.refreshToken).toBe("refresh-1");
    expect(out.error).toBeUndefined();
  });

  it.each([400, 401, 403])("marks the session when the backend refuses the refresh token (%i), without retrying", async (status) => {
    const fetchImpl = vi.fn().mockResolvedValue({ ok: false, status, json: async () => ({}) });
    const sleep = vi.fn();
    const out = await freshToken(token(NOW - 1), { apiBase: API, now: NOW, fetchImpl, sleep });
    expect(out.error).toBe(REFRESH_FAILED);
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    expect(sleep).not.toHaveBeenCalled();
  });

  it("keeps the session, after 3 tries in all, when the backend cannot be reached", async () => {
    const fetchImpl = vi.fn().mockRejectedValue(new Error("down"));
    const sleep = vi.fn().mockResolvedValue(undefined);
    const t = token(NOW - 1);
    const out = await freshToken(t, { apiBase: API, now: NOW, fetchImpl, sleep });
    expect(out.error).toBe(REFRESH_RETRYING);
    expect(out.accessToken).toBe(t.accessToken);
    expect(out.refreshToken).toBe("refresh-1");
    expect(fetchImpl).toHaveBeenCalledTimes(3);
    expect(sleep).toHaveBeenCalledTimes(2);
  });

  it("keeps the session on a 5xx and recovers when a retry succeeds", async () => {
    const fetchImpl = vi.fn()
      .mockResolvedValueOnce({ ok: false, status: 503, json: async () => ({}) })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ data: { access_token: "new-access" } }) });
    const out = await freshToken(token(NOW - 1), { apiBase: API, now: NOW, fetchImpl, sleep: async () => {} });
    expect(out.accessToken).toBe("new-access");
    expect(out.error).toBeUndefined();
    expect(fetchImpl).toHaveBeenCalledTimes(2);
  });

  it("keeps the session on a 5xx that does not go away, and does not loop", async () => {
    const fetchImpl = vi.fn().mockResolvedValue({ ok: false, status: 502, json: async () => ({}) });
    const out = await freshToken(token(NOW - 1), { apiBase: API, now: NOW, fetchImpl, sleep: async () => {} });
    expect(out.error).toBe(REFRESH_RETRYING);
    expect(fetchImpl).toHaveBeenCalledTimes(3);
  });

  it("marks the session when there is no refresh token to trade", async () => {
    const fetchImpl = vi.fn();
    const out = await freshToken(token(NOW - 1, { refreshToken: "" }), { apiBase: API, now: NOW, fetchImpl });
    expect(out.error).toBe(REFRESH_FAILED);
    expect(fetchImpl).not.toHaveBeenCalled();
  });
});
