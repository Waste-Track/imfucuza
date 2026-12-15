# Demo mode

Status: Built, not live

## Why

For pilot demos and tester onboarding we need to run the full household flow without real mobile money and without waiting for a real rider to accept. A real charge deters testers, and there is only a handful of real riders, so an unaccepted offer stalls the demo. Demo mode makes the flow complete end to end on its own, and is off everywhere by default so production behaviour is unchanged unless the flag is set.

## What to build

A single `DEMO_MODE` flag (off by default) that changes two things and nothing else:

- **Payment is simulated.** Charges are auto-confirmed instead of hitting Paystack, so no real money moves. The money still flows through the normal ledger postings and pickup transitions, so escrow, holds and refunds behave as in production.
- **Dispatch auto-assigns.** When a pickup is ready for dispatch, the best-ranked available rider is assigned immediately instead of being sent an offer to accept. The assignment still goes through the real `offer sent` then `offer accepted` transitions.

The flag lives on the Engine (`DEMO_MODE`). The web app follows it: the checkout response carries a `demo` flag, so the one engine setting controls both sides and there is nothing to set on the web app. With it off, the system behaves exactly as before: real Paystack, real offer-and-accept.

## Requirements

- [x] **DEMO-1** With `DEMO_MODE` on, a household payment is confirmed without a real provider charge: the pickup moves from awaiting payment to paid through the normal transition, the escrow hold is posted, and dispatch starts. No real money moves.
- [x] **DEMO-2** With `DEMO_MODE` on, a pickup ready for dispatch is assigned to the best available rider immediately, through the `offer sent` then `offer accepted` transitions, with no rider action. When no rider is available it retries, as normal dispatch does.
- [x] **DEMO-3** With `DEMO_MODE` off (the default), payment and dispatch behave exactly as in production: real Paystack charge, offer sent to a rider who must accept.
- [x] **DEMO-4** The web app skips the Paystack window when the checkout response reports demo mode, confirming the simulated payment directly. The engine flag is the only switch.

## Verify

Backend: `uv run pytest tests/test_demo_mode.py`. Covers payment auto-confirm and ledger hold (DEMO-1), immediate assignment through the transition table (DEMO-2), and that with the flag off the offer-and-accept path is unchanged (DEMO-3).

Frontend: `npm run lint && npm run typecheck && npm test && npm run build`. The payment screen confirms directly when the checkout response reports demo mode (DEMO-4).

## Open work

- Demo mode is for pilots and testers, not a production feature. Turn it off before a real launch.
