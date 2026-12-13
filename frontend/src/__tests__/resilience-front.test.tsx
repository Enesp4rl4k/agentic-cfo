/**
 * Front-end resilience: an upload that timed out, a token refresh the server could not be asked for,
 * the last-resort error page.
 */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";

const { session, signOut, api } = vi.hoisted(() => ({
  session: { value: null as null | { error?: string; accessToken?: string } },
  signOut: vi.fn(),
  api: { get: vi.fn(), post: vi.fn() },
}));
vi.mock("recharts", () => {
  const Null = () => null;
  const Box = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return new Proxy({}, { get: (_t, k) => (k === "ResponsiveContainer" || k.toString().endsWith("Chart") ? Box : Null) });
});
vi.mock("next-auth/react", () => ({ getSession: async () => session.value, signOut }));

import { API_MESSAGES, UPLOAD_TIMEOUT_MS, apiClient, uploadTimeoutError } from "@/lib/api/client";
import { REFRESH_RETRYING } from "@/lib/authRefresh";
import { isAboutTheFile } from "@/lib/upload-formats";
import { getMessages } from "@/lib/i18n";

beforeEach(() => {
  vi.clearAllMocks();
  session.value = { accessToken: "a" };
});

describe("upload timeout", () => {
  it("is 120 s, and the shared 30 s stays for everything else", () => {
    expect(UPLOAD_TIMEOUT_MS).toBe(120_000);
    expect(apiClient.defaults.timeout).toBe(30_000);
  });

  it("says the file may have arrived and points to the recent analyses, not to a blind second upload", () => {
    const out = uploadTimeoutError(Object.assign(new Error(API_MESSAGES.timeout), { timedOut: true })) as Error;
    expect(out.message).toBe(API_MESSAGES.uploadTimeout);
    expect(out.message).toMatch(/ulaşmış olabilir/);
    expect(out.message).toMatch(/Son analizler/);
    expect(isAboutTheFile(out)).toBe(false);
  });

  it("passes every other error on untouched", () => {
    const e = Object.assign(new Error("Dosya çok büyük"), { status: 413 });
    expect(uploadTimeoutError(e)).toBe(e);
  });

  it("is what the upload calls ask for", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { data: { job_id: "j", started: true } } });
    const { validateAndUpload } = await import("@/lib/api/data_quality");
    const { uploadFile } = await import("@/lib/api/cfo");
    await validateAndUpload(new File(["a"], "a.csv"));
    await uploadFile(new File(["a"], "a.csv"));
    expect(post.mock.calls.map((c) => (c[2] as { timeout?: number }).timeout)).toEqual([120_000, 120_000]);
    post.mockRestore();
  });
});

describe("session whose refresh could not reach the server", () => {
  it("is a connection problem for that request, not a sign-out, and nothing is sent", async () => {
    session.value = { error: REFRESH_RETRYING, accessToken: "old" };
    const adapter = vi.fn();
    await expect(apiClient.get("/x", { adapter })).rejects.toThrow(API_MESSAGES.network);
    expect(adapter).not.toHaveBeenCalled();
    expect(signOut).not.toHaveBeenCalled();
  });
});

describe("global-error", () => {
  it("renders its own page outside any provider, in plain Turkish, with a retry action", async () => {
    const { default: GlobalError } = await import("@/app/global-error");
    const copy = getMessages("tr").globalError;
    const html = renderToStaticMarkup(<GlobalError error={Object.assign(new Error("x"), { digest: "abc123" })} reset={() => {}} />);
    expect(html).toContain("<html");
    expect(html).toContain(copy.title);
    expect(html).toContain(copy.retry);
    expect(html).toContain(copy.ref.replace("{digest}", "abc123"));
    expect(html).not.toMatch(/Error: x/);
  });

  it("retries by calling reset", async () => {
    const { default: GlobalError } = await import("@/app/global-error");
    const reset = vi.fn();
    render(<GlobalError error={new Error("x")} reset={reset} />, { container: document.documentElement });
    fireEvent.click(await screen.findByRole("button", { name: getMessages("tr").globalError.retry }));
    expect(reset).toHaveBeenCalledTimes(1);
  });
});
