import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, beforeEach } from "vitest";

const session = { access_token: "dana-token" };
const state = { session: null as typeof session | null };

vi.mock("./supabase", () => ({
  supabase: {
    auth: {
      getSession: async () => ({ data: { session: state.session } }),
      onAuthStateChange: () => ({ data: { subscription: { unsubscribe: () => {} } } }),
      signInWithPassword: async () => ({ error: null }),
      signOut: async () => {},
    },
  },
}));

import { App } from "./App";

const queue = [
  {
    claim_id: "CLM-1001",
    status: "queued",
    claim_type: "trip_delay",
    summary: "Flight canceled",
    position: 0,
  },
  {
    claim_id: "CLM-1004",
    status: "waiting_for_signoff",
    claim_type: "baggage",
    summary: "Bag lost",
    position: 3,
  },
];

function respond(url: string, init?: RequestInit): Response {
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  if (url === "/api/claims") return json(queue);
  if (url === "/api/claims/CLM-1004") {
    return json({
      claim: {
        claim_id: "CLM-1004",
        story: "My bag never arrived.",
        summary: "Bag lost",
        items: [],
        amount_claimed: 1200,
      },
      status: "waiting_for_signoff",
      decision: { decision: "approve", payout: 1200, reason: "covered", over_approval_limit: true },
      paid: 0,
      steps: [{ seq: 1, step: "start", detail: {} }],
      cost: 0.0123,
    });
  }
  if (url === "/api/claims/CLM-1004/sign-off" && init?.method === "POST")
    return json({ status: "signed_off" });
  return json({ detail: "not found" }, 404);
}

describe("dashboard", () => {
  beforeEach(() => {
    state.session = null;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => respond(url, init)),
    );
  });

  it("shows the sign-in form when nobody is signed in", async () => {
    render(<App />);
    expect(await screen.findByRole("form", { name: "Sign in" })).toBeInTheDocument();
  });

  it("lists the queue for a signed-in handler", async () => {
    state.session = session;
    render(<App />);
    expect(await screen.findByText("CLM-1001")).toBeInTheDocument();
    expect(screen.getByText("Flight canceled")).toBeInTheDocument();
  });

  it("offers sign-off only for a claim waiting for it", async () => {
    state.session = session;
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "CLM-1004" }));
    expect(await screen.findByRole("button", { name: "Sign off" })).toBeInTheDocument();
  });

  it("posts sign-off with the handler's token", async () => {
    state.session = session;
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "CLM-1004" }));
    await userEvent.click(await screen.findByRole("button", { name: "Sign off" }));
    await waitFor(() => {
      const calls = vi.mocked(fetch).mock.calls;
      const signOff = calls.find(([url]) => url === "/api/claims/CLM-1004/sign-off");
      expect(signOff).toBeDefined();
      expect((signOff![1] as RequestInit).headers).toMatchObject({ Authorization: "Bearer dana-token" });
    });
  });
});
