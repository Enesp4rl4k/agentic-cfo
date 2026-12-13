import { describe, expect, it, vi } from "vitest";

vi.mock("next-auth/react", () => ({ getSession: vi.fn(), signOut: vi.fn() }));

import { API_MESSAGES, apiErrorMessage } from "@/lib/api/client";
import { classifyError } from "@/lib/api/errorKind";

describe("apiErrorMessage", () => {
  it("shows the server's own Turkish sentence", () => {
    expect(apiErrorMessage({ response: { data: { detail: "Analiz bulunamadı." } } })).toBe("Analiz bulunamadı.");
    expect(apiErrorMessage({ response: { data: { detail: { message: "Plan sınırına ulaştınız." } } } })).toBe(
      "Plan sınırına ulaştınız.",
    );
  });

  it("shows the sentence of a structured refusal the envelope carries as `details` (the plan limit)", () => {
    const sentence = "Aylık dosya yükleme limitiniz doldu (3/3, paket: Ücretsiz).";
    expect(apiErrorMessage({ response: { status: 402, data: { error: "İstek hatası", details: { error: "plan_limit_exceeded", message: sentence } } } })).toBe(sentence);
  });

  it("answers in Turkish when the server said nothing readable", () => {
    expect(apiErrorMessage({ code: "ERR_NETWORK", message: "Network Error" })).toBe(API_MESSAGES.network);
    expect(apiErrorMessage({ code: "ECONNABORTED", message: "timeout of 30000ms exceeded" })).toBe(API_MESSAGES.timeout);
    expect(apiErrorMessage({ response: { data: { detail: [{ msg: "field required" }] } } })).toBe(API_MESSAGES.invalidInput);
    expect(apiErrorMessage({ response: { status: 500, data: {} } })).toBe(API_MESSAGES.unknown);
  });
});

describe("classifyError", () => {
  const withStatus = (status: number | undefined, message: string) => Object.assign(new Error(message), { status });

  it("goes by the HTTP status first, whatever the message says", () => {
    expect(classifyError(withStatus(404, API_MESSAGES.unknown))).toBe("notfound");
    expect(classifyError(withStatus(403, API_MESSAGES.unknown))).toBe("auth");
    expect(classifyError(withStatus(401, "Oturumunuzun süresi doldu."))).toBe("auth");
  });

  it("falls back to the message when there is no status", () => {
    expect(classifyError(withStatus(undefined, API_MESSAGES.network))).toBe("network");
    expect(classifyError(withStatus(undefined, API_MESSAGES.timeout))).toBe("network");
    expect(classifyError(withStatus(undefined, "Analiz bulunamadı."))).toBe("notfound");
    expect(classifyError(withStatus(500, API_MESSAGES.unknown))).toBe("unknown");
  });
});
