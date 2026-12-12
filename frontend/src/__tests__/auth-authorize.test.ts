/**
 * `authorize()` runs in the Next.js server and calls the backend itself: what it forwards, and what it says when
 * the backend refuses. A wrong password stays the one generic answer (null); the limit and an outage are named.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

type Authorize = (c: Record<string, string>, req: { headers: Record<string, unknown> }) => Promise<unknown>;

async function load(env: Record<string, string | undefined> = {}) {
  vi.resetModules();
  for (const [k, v] of Object.entries(env)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  const { authOptions } = await import("@/lib/auth");
  const provider = authOptions.providers[0] as unknown as { options: { authorize: Authorize } };
  return provider.options.authorize;
}

const creds = { email: "ada@example.com", password: "yanlis" };
const answer = (status: number, headers: Record<string, string> = {}, body: unknown = {}) =>
  ({ ok: status < 400, status, headers: new Headers(headers), json: async () => body });
const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  delete process.env.BACKEND_INTERNAL_URL;
});

describe("the answer to a refused sign-in", () => {
  it("names the limit, with Retry-After, when the backend says 429", async () => {
    const authorize = await load();
    fetchMock.mockResolvedValue(answer(429, { "Retry-After": "45" }));
    await expect(authorize(creds, { headers: {} })).rejects.toThrow("rate_limited:45");
  });

  it("names the limit without a wait when Retry-After is missing", async () => {
    const authorize = await load();
    fetchMock.mockResolvedValue(answer(429));
    await expect(authorize(creds, { headers: {} })).rejects.toThrow(/^rate_limited$/);
  });

  it.each([500, 502, 503])("names an outage for %i", async (status) => {
    const authorize = await load();
    fetchMock.mockResolvedValue(answer(status));
    await expect(authorize(creds, { headers: {} })).rejects.toThrow("login_unavailable");
  });

  it("names an outage when the backend cannot be reached", async () => {
    const authorize = await load();
    fetchMock.mockRejectedValue(new TypeError("fetch failed"));
    await expect(authorize(creds, { headers: {} })).rejects.toThrow("login_unavailable");
  });

  it("keeps a wrong password (401) a plain refusal", async () => {
    const authorize = await load();
    fetchMock.mockResolvedValue(answer(401, { "Retry-After": "30" }));
    await expect(authorize(creds, { headers: {} })).resolves.toBeNull();
  });

  it("still tells an unverified address apart", async () => {
    const authorize = await load();
    fetchMock.mockResolvedValue(answer(403, {}, { data: { state: "email_unverified" } }));
    await expect(authorize(creds, { headers: {} })).rejects.toThrow("email_unverified");
  });
});

describe("which customer the backend is told about", () => {
  it("calls the backend over the private network and forwards the address Caddy saw (the last entry)", async () => {
    const authorize = await load({ BACKEND_INTERNAL_URL: "http://backend:8000" });
    fetchMock.mockResolvedValue(answer(401));
    await authorize(creds, { headers: { "x-forwarded-for": "6.6.6.6, 198.51.100.7" } });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://backend:8000/api/v1/auth/login");
    expect(init.headers["X-Forwarded-For"]).toBe("198.51.100.7");
  });

  it("forwards nothing when there is no usable address", async () => {
    const authorize = await load({ BACKEND_INTERNAL_URL: "http://backend:8000" });
    fetchMock.mockResolvedValue(answer(401));
    await authorize(creds, { headers: { "x-forwarded-for": "<script>" } });
    await authorize(creds, { headers: {} });
    for (const [, init] of fetchMock.mock.calls) expect(init.headers["X-Forwarded-For"]).toBeUndefined();
  });

  it("uses the public API address when no internal one is set", async () => {
    const authorize = await load({ BACKEND_INTERNAL_URL: undefined, NEXT_PUBLIC_API_URL: "https://api.example.com" });
    fetchMock.mockResolvedValue(answer(401));
    await authorize(creds, { headers: {} });
    expect(fetchMock.mock.calls[0][0]).toBe("https://api.example.com/api/v1/auth/login");
  });
});
