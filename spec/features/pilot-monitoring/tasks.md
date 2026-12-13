# Pilot monitoring tasks

Split into four PRs, one per requirement. PR1 is unblocked. PR2 and PR3 each need a decision from the Open work list before coding.

## PR1 — Dashboard (MON-1)

- [x] `GET /v1/admin/metrics` on the supervisor router, `SupervisorDep` guard, returning S1-S6 numbers plus a trend window.
- [x] Aggregation module `backend/app/domain/monitoring.py` querying `events`, `verification_decisions`, `pickup_requests`, `complaint_decisions`, `notifications`, `dispatch_offers`.
- [x] Engine health in the same payload: last tick time, job-queue backlog, failed provider calls.
- [x] Backend tests, one per signal, each naming MON-1.
- [x] Frontend `Monitoring` screen under `screens/supervisor/`, nav item + route in `Console.tsx`, `admin.metrics()` in `admin.ts`.
- [x] Mark S3 and the USSD half of S5 as "pending data" in the UI until MON-2 and a USSD gateway land.

## PR2 — Audit sampling (MON-2)

- [x] Route a set share of auto-accepted plastic pickups into `review_items.type='audit_sample'`.
- [x] Setting for the rate in `policy.md`.
- [x] Audit verdict endpoint so a supervisor's opinion on a sampled auto-accept feeds S3.
- [x] Tests naming MON-2. S3 numbers become meaningful once this runs.

## PR3 — Alerts (MON-3)

- [x] Alert when ticks stop: an external monitor watches /health's last_tick_at (documented), since an in-Engine check dies with the scheduler.
- [x] Alert when time-to-completion passes 2 hours for a day.
- [x] Tests naming MON-3.

## PR4 — Collusion and fast-completion flags (MON-4)

- [x] Flag repeat household/rider pairings (threat model T8).
- [x] Flag unusually fast completions, against a configurable threshold.
- [x] Surface flags on the dashboard. Tests naming MON-4.
