import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CompanyPrivacy } from "@/components/privacy/CompanyPrivacy";
import { en } from "@/lib/i18n/messages/en";
import { tr } from "@/lib/i18n/messages/tr";
import { clientError } from "./dashboard-mocks";

const { client } = vi.hoisted(() => ({ client: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/api/client", () => ({ apiClient: client }));
vi.mock("@/hooks/useI18n", () => ({ useI18n: () => ({ locale: "tr", t: tr }) }));

// The sentence the server sends with its 409 (backend: privacy.subscription_guard.OWNER_MESSAGE).
const REFUSAL =
  'Bu şirketin etkin bir ücretli aboneliği var; silme, abonelik iptal edilmeden başlatılamaz. Önce aboneliği iptal edin: ' +
  'Faturalama sayfasında "Aboneliği yönet"e basın (İngilizce arayüzde Billing > Manage subscription; Stripe müşteri portalı ' +
  "açılır), aboneliği orada hemen iptal edin ve silme talebini yeniden verin.";

afterEach(() => vi.clearAllMocks());

function show() {
  client.get.mockResolvedValue({ data: { data: { requests: [] } } });
  return render(<CompanyPrivacy isOwner initialExport={null} coolingOffDays={7} supportContact={null} />);
}

describe("Şirket verisi: silme talebi reddedilince", () => {
  it("shows the owner the server's own 409 sentence, and the control it names exists on the billing page", async () => {
    client.post.mockRejectedValue(clientError(409, REFUSAL)); // as the shared client throws it: no `.response`
    show();
    fireEvent.click(await screen.findByRole("button", { name: tr.settingsPrivacy.company.eraseRequest }));
    expect(await screen.findByText(REFUSAL)).toBeTruthy();
    expect(screen.queryByText(tr.settingsPrivacy.company.eraseFailed)).toBeNull();
    // the sentence names the real buttons (tr and en), never the one that does not exist
    expect(REFUSAL).toContain(`"${tr.billing.managePortal}"`);
    expect(REFUSAL).toContain(en.billing.managePortal);
    expect(REFUSAL).not.toContain("Aboneliği iptal et");
  });

  it("falls back to the generic failure text when the 409 carries no sentence", async () => {
    client.post.mockRejectedValue(clientError(409));
    show();
    fireEvent.click(await screen.findByRole("button", { name: tr.settingsPrivacy.company.eraseRequest }));
    await waitFor(() => expect(screen.getByText(tr.settingsPrivacy.company.eraseFailed)).toBeTruthy());
  });
});

describe("Şirket verisi: silme talepleri okunamayınca", () => {
  it("says the list could not be loaded (a request already running must not look like none), and says no permission on a 403", async () => {
    client.get.mockRejectedValueOnce(Object.assign(new Error("boom"), { status: 500 }));
    const { unmount } = render(<CompanyPrivacy isOwner initialExport={null} coolingOffDays={7} supportContact={null} />);
    expect((await screen.findByRole("alert")).textContent).toBe(tr.roleGate.loadFailed);
    unmount();
    client.get.mockRejectedValueOnce(Object.assign(new Error("forbidden"), { status: 403 }));
    render(<CompanyPrivacy isOwner initialExport={null} coolingOffDays={7} supportContact={null} />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
  });
});
