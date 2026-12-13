# Live pickup tracking

Status: Done

## Why

After a household pays, the status screen is a plain checklist. People expect what a ride-hailing app gives them: a map, the riders nearby while one is being found, and the assigned rider moving towards them with a rough time to arrival. This keeps the household confident the pickup is really happening and cuts "where is my rider" calls.

## What to build

A map-based tracking view on the household pickup screen, fed by the same locations dispatch already uses.

- While a rider is being found (`pending_dispatch`, `offered`): the household's point, a search radius, and dots for the on-duty riders within range, with a count.
- Once a rider is assigned (`assigned`, `awaiting_pin`): the household's point and the rider's latest point, the straight-line distance, and a rough ETA from that distance.

The ETA is an estimate from straight-line distance and an average tricycle speed. It is labelled as rough, never a promise.

## Requirements

- [x] **TRK-1** A household can read a tracking payload for its own pickup: the pickup point, the search radius, nearby riders while finding one, and the assigned rider's point, distance and ETA once assigned. Another household gets 404.
- [x] **TRK-2** Nearby rider points are shown only while no rider is assigned. Once assigned, only the assigned rider's point is returned.
- [x] **TRK-3** The pickup screen shows a map with the household and rider markers, the distance and ETA, for a pickup that is being found or on the way.

## Verify

Backend: `uv run pytest tests/test_tracking.py`. Covers the household guard (404 for someone else's pickup), the finding-vs-assigned shape (TRK-1, TRK-2), and an assigned rider's distance and ETA.

Frontend: `npm run lint && npm run typecheck && npm test && npm run build`. The map renders from a tracking payload (TRK-3).

## Open work

- The ETA is straight-line, not routed. Good enough for a pilot; a routing provider would make it accurate.
- Rider location is as fresh as the rider's last report. USSD riders self-report, so their marker can lag.
