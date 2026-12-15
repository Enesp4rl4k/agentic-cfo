/** /iliskili-taraf: 403 says no permission (not "Sicil boş"), 200 with nothing keeps the empty register, 500 says it failed. */
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { useSession } from "next-auth/react";

import { getMessages } from "@/lib/i18n";

const { api } = vi.hoisted(() => ({
  api: {
    listRelatedParties: vi.fn(), fetchCounterpartySuggestions: vi.fn(), checkCounterparty: vi.fn(),
    createRelatedParty: vi.fn(), deactivateRelatedParty: vi.fn(),
  },
}));
vi.mock("@/lib/api/relatedParty", () => api);
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);

import RelatedPartyPage from "@/app/(dashboard)/iliskili-taraf/page";

const tr = getMessages("tr");
const refused = Object.assign(new Error("forbidden"), { status: 403 });
const broken = Object.assign(new Error("Sunucu hatası"), { status: 500 });

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(useSession).mockReturnValue({
    data: { user: { id: "u1", email: "a@b.c", role: "viewer", orgId: "org1" }, accessToken: "tok" },
    status: "authenticated",
  } as never);
  api.fetchCounterpartySuggestions.mockResolvedValue({ suggestions: [] });
});

describe("/iliskili-taraf", () => {
  it("403 says no permission, not 'register empty'", async () => {
    api.listRelatedParties.mockRejectedValue(refused);
    render(<RelatedPartyPage />);
    expect(await screen.findByTestId("no-permission")).toBeTruthy();
    expect(screen.queryByText(tr.iliskiliTaraf.register.empty)).toBeNull();
  });
  it("200 with nothing shows the empty register", async () => {
    api.listRelatedParties.mockResolvedValue({ parties: [] });
    render(<RelatedPartyPage />);
    expect(await screen.findByText(tr.iliskiliTaraf.register.empty)).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
  it("500 shows the failure text", async () => {
    api.listRelatedParties.mockRejectedValue(broken);
    render(<RelatedPartyPage />);
    expect(await screen.findByText("Sunucu hatası")).toBeTruthy();
    expect(screen.queryByTestId("no-permission")).toBeNull();
  });
});
