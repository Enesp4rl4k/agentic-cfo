import { readFileSync } from "node:fs";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FeedbackWidget } from "@/components/ui/feedback-widget";
import DashboardError from "@/app/(dashboard)/error";
import { summarizeError } from "@/lib/feedback-bus";
import { en } from "@/lib/i18n/messages/en";
import { tr } from "@/lib/i18n/messages/tr";

vi.mock("@/hooks/useI18n", () => ({ useI18n: () => ({ locale: "tr", t: tr }) }));
vi.mock("next/navigation", () => ({ usePathname: () => "/nakit-radari" }));

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockResolvedValue({ ok: true, status: 201, json: async () => ({ data: { feedback_id: "f1" } }) });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

const openForm = () => fireEvent.click(screen.getByRole("button", { name: tr.feedback.open }));
const commentBox = () => screen.getByPlaceholderText(tr.feedback.commentPlaceholder) as HTMLTextAreaElement;

describe("FeedbackWidget", () => {
  it("is mounted in the dashboard shell", () => {
    const layout = readFileSync("src/app/(dashboard)/layout.tsx", "utf8");
    expect(layout).toContain("<FeedbackWidget");
  });

  it("is a labelled button in the top bar, not a floating layer, and opens a dialog that Escape closes", () => {
    render(<FeedbackWidget />);
    const trigger = screen.getByTestId("feedback-open");
    expect(trigger.getAttribute("aria-label")).toBe(tr.feedback.open);
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(trigger);
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(document.activeElement).toBe(commentBox());
    fireEvent.keyDown(commentBox(), { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("does not send an empty form", () => {
    render(<FeedbackWidget />);
    openForm();
    expect((screen.getByRole("button", { name: tr.feedback.submit }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(tr.feedback.needInput)).toBeTruthy();
  });

  it("posts the backend's payload with the page path and shows success in Turkish", async () => {
    render(<FeedbackWidget jobId="job-1" />);
    openForm();
    fireEvent.click(screen.getByRole("button", { name: tr.feedback.starAria.replace("{label}", tr.feedback.ratingAnalysis).replace("{n}", "4") }));
    fireEvent.click(screen.getByRole("button", { name: tr.feedback.npsAria.replace("{n}", "9") }));
    fireEvent.change(commentBox(), { target: { value: "  Radar işe yaradı  " } });
    fireEvent.click(screen.getByRole("button", { name: tr.feedback.submit }));

    expect(await screen.findByText(tr.feedback.successTitle)).toBeTruthy();
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v1\/pilot\/feedback$/);
    expect(init.headers.Authorization).toBe("Bearer tok");
    expect(JSON.parse(init.body)).toEqual({
      job_id: "job-1",
      nps_score: 9,
      analysis_rating: 4,
      accuracy_rating: null,
      usefulness_rating: null,
      speed_rating: null,
      comment: "Radar işe yaradı",
      biggest_benefit: null,
      biggest_gap: null,
      page_context: "/nakit-radari",
    });
  });

  it("on failure says so, keeps what was written and does not claim success", async () => {
    fetchMock.mockResolvedValue({ ok: false, status: 500, json: async () => ({}) });
    render(<FeedbackWidget />);
    openForm();
    fireEvent.change(commentBox(), { target: { value: "not" } });
    fireEvent.click(screen.getByRole("button", { name: tr.feedback.submit }));
    expect((await screen.findByRole("alert")).textContent).toBe(tr.feedback.errorGeneric);
    expect(screen.queryByText(tr.feedback.successTitle)).toBeNull();
    expect(commentBox().value).toBe("not");
  });

  it("tells an expired session apart from a general failure", async () => {
    fetchMock.mockResolvedValue({ ok: false, status: 401, json: async () => ({}) });
    render(<FeedbackWidget />);
    openForm();
    fireEvent.change(commentBox(), { target: { value: "not" } });
    fireEvent.click(screen.getByRole("button", { name: tr.feedback.submit }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toBe(tr.feedback.errorSession));
  });
});

describe("error page report", () => {
  it("opens the widget prefilled with error type, digest and path only, never the message or stack", () => {
    const err = Object.assign(new Error("Müşteri Ahmet Yılmaz 1.250.000 TL"), { digest: "abc123" });
    err.stack = "Error: secret stack with data";
    render(<><FeedbackWidget /><DashboardError error={err} reset={() => undefined} /></>);
    fireEvent.click(screen.getByRole("button", { name: tr.feedback.errorReport }));
    const text = commentBox().value;
    expect(text).toBe(summarizeError(tr.feedback.errorSummary, err, "/nakit-radari"));
    expect(text).toContain("/nakit-radari");
    expect(text).toContain("abc123");
    expect(text).not.toContain("Ahmet");
    expect(text).not.toContain("secret");
  });
});

describe("summarizeError", () => {
  it("shows anything that is not a plain identifier as missing", () => {
    const s = summarizeError("{path}|{name}|{digest}", { name: "Bad Name <x>", digest: "a b" }, "/x?token=1");
    expect(s).toBe("/x|-|-");
  });
});

describe("feedback copy", () => {
  it("exists in both languages with the same keys", () => {
    expect(Object.keys(en.feedback).sort()).toEqual(Object.keys(tr.feedback).sort());
    expect(tr.feedback.errorReport).toBe("Sorunu bildir");
  });
});
