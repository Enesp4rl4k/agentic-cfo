/**
 * Failed e-mails: owner and admin see each one with the reason in words and may send a failed one again.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useSession } from "next-auth/react";

const { api } = vi.hoisted(() => ({ api: { getFailedEmails: vi.fn(), retryFailedEmail: vi.fn() } }));
vi.mock("@/lib/api/failedEmails", () => api);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { FailedEmailsCard } from "@/components/org/FailedEmailsCard";
import { renderWithQuery } from "./dashboard-mocks";

const as = (role: string) =>
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u", email: "o@x.com", role, orgId: "o" }, accessToken: "tok" },
    status: "authenticated",
  } as unknown as ReturnType<typeof useSession>);

const failed = {
  id: "m1", recipient: "ali@firma.com", subject: "Pazartesi bülteni", kind: "briefing", state: "failed",
  attempts: 5, last_failure: { code: "smtp_not_configured", tr: "e-posta sunucusu ayarlanmamış", en: "x" },
  next_attempt_at: null, created_at: "2026-03-02T09:00:00Z", can_retry: true,
};
const retrying = { ...failed, id: "m2", state: "retrying", attempts: 2, next_attempt_at: "2026-03-02T09:05:00Z", can_retry: false };

beforeEach(() => {
  api.getFailedEmails.mockReset();
  api.retryFailedEmail.mockReset();
  as("owner");
});

describe("FailedEmailsCard", () => {
  it("lists the e-mails with the reason in words and offers a retry only for a failed one", async () => {
    api.getFailedEmails.mockResolvedValue([failed, retrying]);
    renderWithQuery(<FailedEmailsCard />);
    expect(await screen.findAllByText("ali@firma.com")).toHaveLength(2);
    expect(screen.getByText("Gönderilemedi, vazgeçildi")).toBeInTheDocument();
    expect(screen.getAllByText(/Neden: e-posta sunucusu ayarlanmamış/)).toHaveLength(2);
    expect(screen.getByText(/Sistem yeniden deneyecek: \d{2}\.\d{2}\.\d{4} \d{2}:\d{2}$/)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Yeniden gönder" })).toHaveLength(1);
  });

  it("sends the retry for that e-mail and reloads the list", async () => {
    api.getFailedEmails.mockResolvedValueOnce([failed]).mockResolvedValue([]);
    api.retryFailedEmail.mockResolvedValue({ status: "queued" });
    renderWithQuery(<FailedEmailsCard />);
    await userEvent.click(await screen.findByRole("button", { name: "Yeniden gönder" }));
    await waitFor(() => expect(api.retryFailedEmail).toHaveBeenCalledWith("m1"));
    expect(await screen.findByText("Gönderilemeyen e-posta yok.")).toBeInTheDocument();
    expect(screen.getByText("Yeniden sıraya alındı. Birkaç dakika içinde tekrar denenecek.")).toBeInTheDocument();
  });

  it("says so when the retry fails", async () => {
    api.getFailedEmails.mockResolvedValue([failed]);
    api.retryFailedEmail.mockRejectedValue(Object.assign(new Error("x"), { status: 500 }));
    renderWithQuery(<FailedEmailsCard />);
    await userEvent.click(await screen.findByRole("button", { name: "Yeniden gönder" }));
    expect(await screen.findByText(/yeniden gönderilemedi/)).toBeInTheDocument();
    expect(screen.queryByText(/Yeniden sıraya alındı/)).toBeNull();
  });

  it("shows the empty state, the load error and the 403 sentence", async () => {
    api.getFailedEmails.mockResolvedValueOnce([]);
    const first = renderWithQuery(<FailedEmailsCard />);
    expect(await screen.findByText("Gönderilemeyen e-posta yok.")).toBeInTheDocument();
    first.unmount();
    api.getFailedEmails.mockRejectedValueOnce(Object.assign(new Error("x"), { status: 500 }));
    const second = renderWithQuery(<FailedEmailsCard />);
    expect(await screen.findByText("Gönderilemeyen e-postalar alınamadı.")).toBeInTheDocument();
    second.unmount();
    api.getFailedEmails.mockRejectedValueOnce(Object.assign(new Error("x"), { status: 403 }));
    renderWithQuery(<FailedEmailsCard />);
    expect(await screen.findByText(/yalnızca şirketin sahibi ve yöneticileri görebilir/)).toBeInTheDocument();
  });

  it("is not drawn, and asks nothing, for a role that may not see it", () => {
    as("cfo");
    renderWithQuery(<FailedEmailsCard />);
    expect(screen.queryByText("Gönderilemeyen e-postalar")).toBeNull();
    expect(api.getFailedEmails).not.toHaveBeenCalled();
  });
});
