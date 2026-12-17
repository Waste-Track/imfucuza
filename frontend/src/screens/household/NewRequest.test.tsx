import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../lib/api";
import type { Me, PickupView } from "../../lib/types";
import { NewRequest } from "./NewRequest";

vi.mock("../../lib/supabase", () => ({ supabase: { auth: {} } }));

const geo = vi.hoisted(() => ({ currentFix: vi.fn() }));
vi.mock("../../lib/geo", () => geo);

const session = vi.hoisted(() => ({ me: undefined as Me | undefined, refreshMe: vi.fn() }));
vi.mock("../../session", () => ({ useSession: () => session }));

const household = (homeSaved: boolean): Me => ({
  role: "household",
  user_id: "u1",
  name: null,
  status: "active",
  household_id: "h1",
  rider_id: null,
  on_duty: null,
  home_location_saved: homeSaved,
  consent_version: "2026-10-v1",
  leaderboard_consent_version: "2026-10-v1",
  refuse_fee_pesewas: 1000,
});

const renderScreen = () =>
  render(
    <MemoryRouter>
      <NewRequest />
    </MemoryRouter>,
  );

describe("NewRequest", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    geo.currentFix.mockReset().mockResolvedValue({ lat: 5.68, lng: -0.17, accuracy: 10 });
    session.refreshMe.mockReset();
    vi.spyOn(api, "requestPickup").mockResolvedValue({ id: "p1" } as PickupView);
    vi.spyOn(api, "saveHomeLocation").mockResolvedValue({ home_location_saved: true });
  });

  it("sends a saved household's pickup to its home without asking for GPS", async () => {
    session.me = household(true);
    renderScreen();

    expect(screen.getByRole("radio", { name: /My home address/ })).toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Request pickup" }));

    expect(geo.currentFix).not.toHaveBeenCalled();
    expect(api.saveHomeLocation).not.toHaveBeenCalled();
    expect(api.requestPickup).toHaveBeenCalledWith(
      expect.objectContaining({ lat: undefined, lng: undefined }),
      expect.any(String),
    );
  });

  it("asks a household with no home location for GPS and saves it as home (ACC-8)", async () => {
    session.me = household(false);
    renderScreen();

    expect(screen.getByRole("radio", { name: /My home address/ })).toBeDisabled();
    expect(screen.getByRole("radio", { name: /Where I am now/ })).toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Request pickup" }));

    expect(api.saveHomeLocation).toHaveBeenCalledWith({ lat: 5.68, lng: -0.17 });
    expect(api.requestPickup).toHaveBeenCalledWith(
      expect.objectContaining({ lat: 5.68, lng: -0.17 }),
      expect.any(String),
    );
  });

  it("doesn't save the spot as home when the household unticks it (ACC-8)", async () => {
    session.me = household(false);
    renderScreen();

    await userEvent.click(screen.getByRole("checkbox", { name: /save this as my home location/ }));
    await userEvent.click(screen.getByRole("button", { name: "Request pickup" }));

    expect(api.saveHomeLocation).not.toHaveBeenCalled();
    expect(api.requestPickup).toHaveBeenCalled();
  });
});
