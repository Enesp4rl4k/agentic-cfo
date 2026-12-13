/**
 * "Mali müşavirinizi davet edin": the card says what the invitee will see and cannot do, needs an explicit
 * confirmation, invites with the read-only role only, shows the server's refusal instead of "sent", and lists
 * and removes the read-only members. And what a read-only member is shown in the app: no answer buttons, no
 * upload link, one line saying why.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { useSession } from "next-auth/react";

const api = vi.hoisted(() => ({ post: vi.fn(), delete: vi.fn(), get: vi.fn() }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  apiClient: api,
}));

vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import { AccountantInviteCard, type MemberRow } from "@/components/org/AccountantInviteCard";
import { BriefingAnswer } from "@/components/bulten/BriefingAnswer";
import { ReadOnlyNotice } from "@/components/ui/read-only-notice";
import { useI18n } from "@/hooks/useI18n";
import type { MondayBriefing } from "@/lib/api/briefing";
import { renderWithQuery } from "./dashboard-mocks";

const as = (role: string) =>
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "me", email: "o@x.com", role, orgId: "o" }, accessToken: "tok" },
    status: "authenticated",
  } as unknown as ReturnType<typeof useSession>);

const accountant: MemberRow = { user_id: "u2", email: "musavir@buro.com", full_name: "Ayşe Müşavir", role: "viewer" };
const owner: MemberRow = { user_id: "me", email: "o@x.com", full_name: null, role: "owner" };
const cfo: MemberRow = { user_id: "u3", email: "cfo@x.com", full_name: null, role: "cfo" };

function show(members: MemberRow[] = [owner, cfo]) {
  const onChanged = vi.fn();
  renderWithQuery(<AccountantInviteCard members={members} currentUserId="me" onChanged={onChanged} />);
  return onChanged;
}
const type = (email: string) => fireEvent.change(screen.getByLabelText("Mali müşavirinizin e-posta adresi"), { target: { value: email } });

beforeEach(() => {
  api.post.mockReset();
  api.delete.mockReset();
  as("owner");
});

describe("AccountantInviteCard", () => {
  it("says what the invitee will see, what they cannot do, and that access can be removed", () => {
    show();
    for (const line of ["Nakit durumunuz", "Bu haftanın işi", "Haftalık bülten", "Hiçbir şeyi değiştiremez", "Onay veremez", "Dosya yükleyemez"]) {
      expect(screen.getByText(new RegExp(line))).toBeInTheDocument();
    }
    expect(screen.getByText(/karşı tarafın adı ve tutarıyla/)).toBeInTheDocument();
    expect(screen.getByText("Erişimi istediğiniz zaman kaldırabilirsiniz.")).toBeInTheDocument();
  });

  it("does not send before the owner confirms, then invites with the read-only role and nothing else", async () => {
    api.post.mockResolvedValue({ data: { data: { email: "musavir@buro.com", role: "viewer", email_sent: true } } });
    const onChanged = show();
    const send = screen.getByRole("button", { name: "Daveti gönder" });
    type("musavir@buro.com");
    expect(send).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    expect(send).toBeEnabled();
    fireEvent.click(send);
    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(1));
    expect(api.post).toHaveBeenCalledWith("/org/invite", { email: "musavir@buro.com", role: "viewer" });
    expect(await screen.findByText(/musavir@buro.com adresine salt okunur davet/)).toBeInTheDocument();
    expect(onChanged).toHaveBeenCalled();
    expect(screen.getByRole("checkbox")).not.toBeChecked();
  });

  it("shows the server's own message when no mail can be sent, and never says it was sent", async () => {
    api.post.mockRejectedValue({ response: { status: 503, data: { detail: "E-posta gönderimi ayarlanmamış; davet oluşturulmadı." } } });
    const onChanged = show();
    type("musavir@buro.com");
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Daveti gönder" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("E-posta gönderimi ayarlanmamış");
    expect(screen.queryByText(/sıraya alındı/)).toBeNull();
    expect(onChanged).not.toHaveBeenCalled();
  });

  it("lists the read-only members only, and takes access away after asking", async () => {
    api.delete.mockResolvedValue({ data: { data: { removed: true } } });
    const ask = vi.spyOn(window, "confirm");
    const onChanged = show([owner, cfo, accountant]);
    expect(screen.getByText("Salt okunur erişimi olanlar (1)")).toBeInTheDocument();
    expect(screen.queryByText("cfo@x.com")).toBeNull();
    ask.mockReturnValueOnce(false);
    fireEvent.click(screen.getByRole("button", { name: "Ayşe Müşavir için erişimi kaldır" }));
    expect(api.delete).not.toHaveBeenCalled();
    ask.mockReturnValueOnce(true);
    fireEvent.click(screen.getByRole("button", { name: "Ayşe Müşavir için erişimi kaldır" }));
    await waitFor(() => expect(api.delete).toHaveBeenCalledWith("/org/members/u2"));
    expect(onChanged).toHaveBeenCalled();
    ask.mockRestore();
  });
});

describe("what a read-only member is shown", () => {
  const briefing = { week_start: "2026-12-07", fingerprint: "f" } as MondayBriefing;
  function AnswerProbe() {
    const { t } = useI18n();
    return <BriefingAnswer briefing={briefing} copy={t.bulten} />;
  }

  it("gets the one-line notice, and an owner does not", () => {
    as("viewer");
    const { unmount } = renderWithQuery(<ReadOnlyNotice />);
    expect(screen.getByRole("status")).toHaveTextContent("Salt okunur erişim");
    unmount();
    as("owner");
    renderWithQuery(<ReadOnlyNotice />);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("is not shown Yaptım / Ertele / Gerek yok, which would 403; a writer is", () => {
    as("viewer");
    const { unmount } = renderWithQuery(<AnswerProbe />);
    expect(screen.queryByRole("button", { name: "Yaptım" })).toBeNull();
    unmount();
    as("cfo");
    renderWithQuery(<AnswerProbe />);
    expect(screen.getByRole("button", { name: "Yaptım" })).toBeInTheDocument();
  });
});
