# Demo mode

Status: Live on staging and prod (pilot only)

## Why

For pilot demos and tester onboarding we need to run the full household flow without real mobile money and without waiting for a real rider to accept. A real charge deters testers, and there is only a handful of real riders, so an unaccepted offer stalls the demo. Demo mode makes the flow complete end to end on its own, and is off everywhere by default so production behaviour is unchanged unless the flag is set.

## What to build

A single `DEMO_MODE` flag (off by default) that changes these things and nothing else:

- **Payment is simulated.** Charges are auto-confirmed instead of hitting Paystack, so no real money moves. The money still flows through the normal ledger postings and pickup transitions, so escrow, holds and refunds behave as in production.
- **Dispatch auto-assigns.** When a pickup is ready for dispatch, the best-ranked available rider is assigned immediately instead of being sent an offer to accept. The assignment still goes through the real `offer sent` then `offer accepted` transitions.
- **Dispatch works anywhere.** Seeded demo riders aren't real phones, so their GPS fixes go stale within minutes and they sit near the pilot zones, not the tester. In demo mode dispatch ignores the GPS-freshness and distance gates, so the nearest on-duty rider is always a candidate wherever and whenever the demo runs.
- **The leaderboard always shows.** A tester's home is often outside the seeded zones, which would leave the board empty. In demo mode, a home with no zone falls back to the busiest seeded zone so the board is populated.
- **One rider can take every job.** With `DEMO_RIDER_PHONE` set, every pickup goes to that rider, whatever their duty, location or current jobs, so a demo can run on one rider phone.
- **Rider sign-up needs no approval.** A rider who signs up in the app normally waits as pending until a supervisor approves them. In demo mode the account is approved on the spot, so a tester can go on duty straight away.

The flag lives on the Engine (`DEMO_MODE`). The web app follows it: the checkout response carries a `demo` flag, so the one engine setting controls both sides and there is nothing to set on the web app. With it off, the system behaves exactly as before: real Paystack, real offer-and-accept.

## Requirements

- [x] **DEMO-1** With `DEMO_MODE` on, a household payment is confirmed without a real provider charge: the pickup moves from awaiting payment to paid through the normal transition, the escrow hold is posted, and dispatch starts. No real money moves.
- [x] **DEMO-2** With `DEMO_MODE` on, a pickup ready for dispatch is assigned to the best available rider immediately, through the `offer sent` then `offer accepted` transitions, with no rider action. When no rider is available it retries, as normal dispatch does.
- [x] **DEMO-3** With `DEMO_MODE` off (the default), payment and dispatch behave exactly as in production: real Paystack charge, offer sent to a rider who must accept.
- [x] **DEMO-4** The web app skips the Paystack window when the checkout response reports demo mode, confirming the simulated payment directly. The engine flag is the only switch.
- [x] **DEMO-5** With `DEMO_MODE` on, dispatch ignores the GPS-freshness and distance gates, so the nearest on-duty rider is assigned regardless of how stale the fix is or how far the rider is. With the flag off, both gates apply as before.
- [x] **DEMO-6** With `DEMO_MODE` on, a household whose home maps to no zone sees the busiest seeded zone's board instead of an empty one. With the flag off, a home with no zone returns no board, as before.
- [x] **DEMO-7** With `DEMO_MODE` on, a rider who signs up in the app is approved immediately (active, not pending), so they can go on duty and get offers with no supervisor step. With the flag off, the application waits as pending for a supervisor, as RDR-1 requires.
- [x] **DEMO-8** With `DEMO_MODE` on and `DEMO_RIDER_PHONE` set, every pickup is assigned to that rider, even off duty, far away or on another job. If that rider is missing, not active, or cancelled this pickup, normal demo dispatch applies.

## Verify

Backend: `uv run pytest tests/test_demo_mode.py`. Covers payment auto-confirm and ledger hold (DEMO-1), immediate assignment through the transition table (DEMO-2), that with the flag off the offer-and-accept path is unchanged (DEMO-3), that demo dispatch assigns a far rider with a stale fix (DEMO-5), that a zoneless home still gets a board in demo mode (DEMO-6), that a rider sign-up is approved on the spot (DEMO-7), and that every pickup goes to the pinned rider (DEMO-8).

Frontend: `npm run lint && npm run typecheck && npm test && npm run build`. The payment screen confirms directly when the checkout response reports demo mode (DEMO-4).

## Open work

- Demo mode is for pilots and testers, not a production feature. Turn it off before a real launch.
