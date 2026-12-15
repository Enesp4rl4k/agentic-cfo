/** The company currency is confirmed in one place: a list with nothing chosen, owner or admin, and the prompts go without a reload. */
import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { render } from "@testing-library/react";

const { api, session } = vi.hoisted(() => ({
  api: { getBaseCurrency: vi.fn(), confirmBaseCurrency: vi.fn() },
  session: { role: "owner" as string },
}));
vi.mock("@/lib/api/heldRows", () => api);
vi.mock("next-auth/react", () => ({ useSession: () => ({ status: "authenticated", data: { user: { role: session.role } } }) }));
vi.mock("@/hooks/useOrgSettings", async () => (await import("./dashboard-mocks")).orgSettingsModule);
vi.mock("@/components/decisions/DecisionHistoryToggle", () => ({ DecisionHistoryToggle: () => null }));

import { BaseCurrencyCard } from "@/components/org/BaseCurrencyCard";

/** A prompt that reads the same query the real notices read through the radar: it must vanish once the card saves. */
function Prompt() {
  const q = useQuery({ queryKey: ["cash-radar"], queryFn: async () => ({ base_state: api.confirmBaseCurrency.mock.calls.length ? "confirmed" : "ambiguous" }) });
  return q.data?.base_state === "ambiguous" ? <p>Para birimini onayla uyarısı</p> : null;
}

function renderCard() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><Prompt /><BaseCurrencyCard orgId="o1" /></QueryClientProvider>);
}

beforeEach(() => {
  api.getBaseCurrency.mockReset();
  api.confirmBaseCurrency.mockReset();
  session.role = "owner";
  api.getBaseCurrency.mockResolvedValue({ currency: null, confirmed: false, waiting_for_currency: 0 });
  api.confirmBaseCurrency.mockResolvedValue(undefined);
});

describe("BaseCurrencyCard", () => {
  it("has no currency chosen: the list starts on its placeholder and the button waits for a choice", async () => {
    renderCard();
    const select = (await screen.findByLabelText("Para birimi")) as HTMLSelectElement;
    expect(select.value).toBe("");
    expect(screen.getByRole("option", { name: "Para birimi seçin" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Para birimini onayla" })).toBeDisabled();
    expect(api.confirmBaseCurrency).not.toHaveBeenCalled();
  });

  it("saves the chosen currency and the prompt disappears without a reload", async () => {
    const user = userEvent.setup();
    renderCard();
    expect(await screen.findByText("Para birimini onayla uyarısı")).toBeInTheDocument();
    await user.selectOptions(await screen.findByLabelText("Para birimi"), "USD");
    await user.click(screen.getByRole("button", { name: "Para birimini onayla" }));
    await waitFor(() => expect(api.confirmBaseCurrency).toHaveBeenCalledWith("USD", false));
    await waitFor(() => expect(screen.queryByText("Para birimini onayla uyarısı")).toBeNull());
  });

  it("tells a member who may not decide who may, and offers no list", async () => {
    session.role = "analyst";
    renderCard();
    expect(await screen.findByText("Şirket para birimini yalnızca şirketin sahibi ya da yöneticisi onaylayabilir.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Para birimi")).toBeNull();
  });

  it("is not drawn once the currency is confirmed", async () => {
    api.getBaseCurrency.mockResolvedValue({ currency: "TRY", confirmed: true, waiting_for_currency: 0 });
    renderCard();
    await waitFor(() => expect(api.getBaseCurrency).toHaveBeenCalled());
    expect(screen.queryByTestId("base-currency-card")).toBeNull();
  });

  it("asks first when the change would move existing figures out of the headline", async () => {
    const user = userEvent.setup();
    api.getBaseCurrency.mockImplementation(async (to?: string) => ({
      currency: null, confirmed: false, waiting_for_currency: 0,
      ...(to ? { change: { from: "TRY", to, rows_left_out: 4, needs_confirmation: true } } : {}),
    }));
    renderCard();
    await user.selectOptions(await screen.findByLabelText("Para birimi"), "USD");
    await user.click(screen.getByRole("button", { name: "Para birimini onayla" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(api.confirmBaseCurrency).not.toHaveBeenCalled();
  });
});
