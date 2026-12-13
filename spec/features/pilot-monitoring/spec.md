# Pilot monitoring

**Prefix:** MON
**Status:** Done

## Why

During the pilot we need to know whether pickups arrive within 2 hours, whether riders and households trust the outcomes, and whether the classifier is drifting. The [scope specification](../../README.md#12-measurement-and-monitoring-stub) defines six signals. The data for them is already collected, but nothing shows them yet.

## What to build

A monitoring page in the supervisor console, built from the event log and ledger:

| Signal | Shows | Source |
| --- | --- | --- |
| S1 | Classifier confidence over time, per plastic type | The classifier's `/metrics` endpoint, which already reports it |
| S2 | Override rate per rider | Rider decisions on unsure photos |
| S3 | False-accept and false-reject rates on audited samples | Supervisor verification decisions compared with the classifier's |
| S4 | Dispute rate and outcome, by rider and zone | Complaints and disputes |
| S5 | SMS delivery and USSD response rates | Delivery reports from mNotify and the USSD gateway |
| S6 | Time from request to completion, by zone and time of day | Pickup events |

Also:
- **Audit sampling.** 1 in 10 auto-accepted pickups goes to the review queue (`AUDIT_SAMPLE_RATE`). A supervisor records an audit verdict on it, and a verdict of reject counts as a false accept (S3).
- **Engine health.** Last tick time, job queue backlog, and failed provider calls.
- **Activity log.** A detailed feed of the newest event-log rows in the window, alongside the aggregate signals, so a supervisor can read what actually happened, not just the totals.

## Requirements

- [x] **MON-1** Each of signals S1 to S6 has a number and a trend on the console, with a detailed activity log of recent events alongside them.
- [x] **MON-2** Audit sampling puts a set share of auto-accepted pickups in the review queue. A supervisor's audit verdict on a sampled pickup feeds the S3 false-accept rate.
- [x] **MON-3** A supervisor gets an SMS when the day's typical completion passes 2 hours. Ticks-stopped is watched by an external monitor on `/health`, not the Engine (see backend/README).
- [x] **MON-4** Repeat household and rider pairings and unusually fast completions are flagged on the dashboard (threat model T8).

## Verify

Backend: `uv run pytest tests/test_monitoring.py`. MON-1 is covered there (the metrics endpoint, the supervisor guard, and a completed pickup moving S1, S5 and S6). MON-2 is covered in `tests/test_audit_sampling.py`. MON-3 is covered in `tests/test_alerts.py`. MON-4 is covered in `tests/test_monitoring.py`.

## Open work

None open. The audit-sampling rate (10%) and the alert channel (SMS to a supervisor) are settled.
