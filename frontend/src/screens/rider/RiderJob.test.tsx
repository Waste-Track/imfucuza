import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../lib/api";
import type { JobView } from "../../lib/types";
import { RiderJob } from "./RiderJob";

vi.mock("../../lib/supabase", () => ({ supabase: { auth: {} } }));
vi.mock("../../components/RiderMap", () => ({ RiderMap: () => <div>map</div> }));
vi.mock("./duty", () => ({ useDuty: () => ({ position: undefined }) }));

const job: JobView = {
  pickup_id: "p1",
  offering: "refuse",
  status: "assigned",
  lat: 5.68,
  lng: -0.17,
  address_text: "House 12",
  household_phone: null,
  earning_pesewas: 700,
  declared_type: null,
  weight_g: null,
  verification_outcome: "none",
};

function show() {
  render(
    <MemoryRouter initialEntries={["/jobs/p1"]}>
      <Routes>
        <Route path="/jobs/:id" element={<RiderJob />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("RiderJob cancel (RDR-7)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "riderCancel").mockResolvedValue(undefined);
  });

  it("hands the job back with the reason the rider picked", async () => {
    vi.spyOn(api, "jobs").mockResolvedValue([job]);
    show();

    await userEvent.click(await screen.findByRole("button", { name: "Can't do this job" }));
    const handBack = screen.getByRole("button", { name: "Hand it back" });
    expect(handBack).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Too far away"));
    await userEvent.click(handBack);

    expect(api.riderCancel).toHaveBeenCalledWith("p1", "too_far");
    expect(await screen.findByText("Job handed back")).toBeInTheDocument();
  });

  it("offers no cancel once the PIN step has started", async () => {
    vi.spyOn(api, "jobs").mockResolvedValue([{ ...job, status: "awaiting_pin" }]);
    show();

    expect(await screen.findByText("Confirm pickup")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Can't do this job" })).not.toBeInTheDocument();
  });
});
