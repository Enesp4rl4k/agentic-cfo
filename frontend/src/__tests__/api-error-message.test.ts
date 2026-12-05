import { describe, expect, it, vi } from "vitest";

vi.mock("next-auth/react", () => ({ getSession: vi.fn(), signOut: vi.fn() }));

import { API_MESSAGES, apiErrorMessage } from "@/lib/api/client";

describe("apiErrorMessage", () => {
  it("shows the server's own Turkish sentence", () => {
    expect(apiErrorMessage({ response: { data: { detail: "Analiz bulunamadı." } } })).toBe("Analiz bulunamadı.");
    expect(apiErrorMessage({ response: { data: { detail: { message: "Plan sınırına ulaştınız." } } } })).toBe(
      "Plan sınırına ulaştınız.",
    );
  });

  it("answers in Turkish when the server said nothing readable", () => {
    expect(apiErrorMessage({ code: "ERR_NETWORK", message: "Network Error" })).toBe(API_MESSAGES.network);
    expect(apiErrorMessage({ code: "ECONNABORTED", message: "timeout of 30000ms exceeded" })).toBe(API_MESSAGES.timeout);
    expect(apiErrorMessage({ response: { data: { detail: [{ msg: "field required" }] } } })).toBe(API_MESSAGES.invalidInput);
    expect(apiErrorMessage({ response: { status: 500, data: {} } })).toBe(API_MESSAGES.unknown);
  });
});
