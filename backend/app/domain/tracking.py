"""Live pickup tracking for the household (TRK-1, TRK-2).

Read-only. Reuses the locations and the distance maths dispatch already relies
on: where the pickup is, which on-duty riders are near it while one is being
found, and once a rider is assigned, that rider's latest point with a rough
straight-line ETA. The ETA is an estimate, never a promise.
"""

from math import ceil
from typing import Any
from uuid import UUID

from app.config import get_settings
from app.db import Conn
from app.domain.dispatch import haversine_m

# Pickup states in which a rider has been assigned and is heading over.
_ASSIGNED = ("assigned", "awaiting_pin", "arrived")
# How many nearby rider dots to send while a rider is being found.
_MAX_NEARBY = 8


def _eta_minutes(distance_m: float) -> int:
    """A rough time to arrival from straight-line distance, floored at 1 min."""
    speed_mps = get_settings().tracking_rider_speed_kmh * 1000 / 3600
    return max(1, ceil(distance_m / speed_mps / 60))


async def tracking(conn: Conn, pickup_id: UUID, *, household_id: UUID) -> dict[str, Any]:
    """The tracking payload for one of the household's own pickups. Raises
    LookupError if the pickup is not this household's, so the API returns 404."""
    settings = get_settings()
    cur = await conn.execute(
        """
        select status, lat, lng, assigned_rider_id
          from engine.pickup_requests
         where id = %s and household_id = %s
        """,
        (pickup_id, household_id),
    )
    pickup = await cur.fetchone()
    if pickup is None:
        raise LookupError("pickup not found")

    assigned_id = pickup["assigned_rider_id"]
    out: dict[str, Any] = {
        "status": pickup["status"],
        "pickup": {"lat": pickup["lat"], "lng": pickup["lng"]},
        "radius_m": settings.dispatch_radius_m,
        "rider": None,
        "riders_nearby": [],
    }
    # Nothing to place on a map without the pickup's own point.
    if pickup["lat"] is None or pickup["lng"] is None:
        return out

    locs = await conn.execute(
        """
        with latest as (
            select distinct on (l.rider_id)
                   l.rider_id, l.lat, l.lng, l.source, l.received_at
              from engine.rider_locations l
             where l.received_at > now() - make_interval(secs => %(fresh)s)
             order by l.rider_id, l.received_at desc, l.reported_at desc
        )
        select r.id as rider_id, u.name, u.phone_e164, l.lat, l.lng, l.source,
               extract(epoch from now() - l.received_at)::int as age_s
          from engine.riders r
          join engine.users u on u.id = r.user_id
          join latest l on l.rider_id = r.id
         where r.on_duty and u.status = 'active'
        """,
        {"fresh": settings.self_report_fresh_s},
    )

    nearby = []
    for row in await locs.fetchall():
        distance = round(haversine_m(pickup["lat"], pickup["lng"], row["lat"], row["lng"]))
        if assigned_id is not None and row["rider_id"] == assigned_id:
            out["rider"] = {
                "name": row["name"],
                "phone": row["phone_e164"],
                "lat": row["lat"],
                "lng": row["lng"],
                "distance_m": distance,
                "eta_minutes": _eta_minutes(distance),
                "source": row["source"],
                "age_s": row["age_s"],
            }
        elif distance <= settings.dispatch_radius_m:
            nearby.append({"lat": row["lat"], "lng": row["lng"], "distance_m": distance})

    # Only reveal the field of nearby riders while one is still being found
    # (TRK-2). Once assigned, the household tracks just their own rider.
    if assigned_id is None and pickup["status"] not in _ASSIGNED:
        nearby.sort(key=lambda r: r["distance_m"])
        out["riders_nearby"] = nearby[:_MAX_NEARBY]
    return out
