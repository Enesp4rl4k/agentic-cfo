/**
 * What the shared client REALLY throws, and how the screens read it.
 *
 * The response interceptor drops the axios error and rejects with an Error that carries the HTTP status and the
 * server's own sentence; there is no `.response` on it. Screens that read `error.response.status` or
 * `error.response.data.error` therefore never saw a refusal: the owner got "kaydedilemedi" instead of the reason,
 * and a 403 on the cheque list was retried and drawn as an error. The failures here come out of the real
 * interceptor (a request whose adapter answers 4xx), not out of a hand-written axios shape.
 */
import { describe, expect, it, vi } from "vitest";

vi.mock("next-auth/react", () => ({ getSession: vi.fn().mockResolvedValue(null), signOut: vi.fn() }));

import { API_MESSAGES, apiClient } from "@/lib/api/client";
import { errorStatus, serverSentence } from "@/lib/api/errors";
import { planChangeError } from "@/lib/api/planChanges";
import { detailOf, statusOf as privacyStatusOf } from "@/components/privacy/types";
import { statusOf } from "@/hooks/useCekSenet";
import { clientError } from "./dashboard-mocks";

/** A request through the real client whose server answers `status` with `data`: what the caller's `catch` receives. */
async function thrownBy(status: number, data: unknown): Promise<unknown> {
  try {
    await apiClient.get("/anything", {
      adapter: () => Promise.reject({ response: { status, data, headers: {}, config: {} } }),
    });
  } catch (e) {
    return e;
  }
  throw new Error("the request did not fail");
}

const REFUSAL = "Bu ödeme için karar bekleyen bir öneri zaten var.";

describe("the error the shared client throws", () => {
  it("is an Error with the status and the server's sentence, and has no `.response`", async () => {
    const e = (await thrownBy(409, { detail: REFUSAL })) as Error & Record<string, unknown>;
    expect(e).toBeInstanceOf(Error);
    expect(e.message).toBe(REFUSAL);
    expect(e.status).toBe(409);
    expect(e.serverSaid).toBe(true);
    expect("response" in e).toBe(false);
  });

  it("is read by the screens' helpers: the status and the server's own words", async () => {
    const byDetail = await thrownBy(409, { detail: REFUSAL });
    const byEnvelope = await thrownBy(409, { data: null, error: REFUSAL });
    for (const e of [byDetail, byEnvelope]) {
      expect(errorStatus(e)).toBe(409);
      expect(serverSentence(e)).toBe(REFUSAL);
      expect(planChangeError(e)).toBe(REFUSAL);
      expect(detailOf(e)).toBe(REFUSAL);
      expect(privacyStatusOf(e)).toBe(409);
    }
    // the cheque list: a 403 is a refusal (not retried, drawn as nothing), which needs the status
    expect(statusOf(await thrownBy(403, { detail: "Bu rol çek ve senetleri göremez." }))).toBe(403);
  });

  it("gives no sentence when the server gave none: the caller's own words are shown, not the client's fallback", async () => {
    const e = (await thrownBy(409, {})) as Error & Record<string, unknown>;
    expect(e.message).toBe(API_MESSAGES.unknown);
    expect(e.serverSaid).toBe(false);
    expect(errorStatus(e)).toBe(409);
    expect(serverSentence(e)).toBeNull();
    expect(planChangeError(e)).toBeNull();
  });

  it("has no status and no sentence when the server never answered", async () => {
    let e: unknown;
    try {
      await apiClient.get("/anything", { adapter: () => Promise.reject({ code: "ERR_NETWORK", message: "Network Error" }) });
    } catch (caught) {
      e = caught;
    }
    expect((e as Error).message).toBe(API_MESSAGES.network);
    expect(errorStatus(e)).toBeUndefined();
    expect(serverSentence(e)).toBeNull();
  });

  it("is what the page tests reject with (`clientError`), field for field", async () => {
    const shape = (e: unknown) => ({ ...(e as object), message: (e as Error).message, isError: e instanceof Error });
    expect(shape(clientError(409, REFUSAL))).toEqual(shape(await thrownBy(409, { detail: REFUSAL })));
    expect(shape(clientError(403))).toEqual(shape(await thrownBy(403, {})));
  });
});

describe("a call that did not go through the shared client", () => {
  it("is still read in the raw axios shape", () => {
    const raw = { response: { status: 409, data: { error: REFUSAL } } };
    expect(errorStatus(raw)).toBe(409);
    expect(serverSentence(raw)).toBe(REFUSAL);
    expect(errorStatus(new Error("boom"))).toBeUndefined();
    expect(serverSentence(new Error("boom"))).toBeNull();
    expect(serverSentence(null)).toBeNull();
  });
});
