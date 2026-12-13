"""Pilot monitoring: the six signals the supervisor console shows (MON-1).

Everything here is read-only aggregation over the append-only event log and the
operational tables. Rates are worked out in Python from plain counts so the SQL
stays easy to read and the maths is easy to test.

S3 (false-accept and false-reject) needs audit sampling, which is MON-2. Until
that lands there are too few audited samples to report, so S3 comes back marked
pending. The USSD half of S5 is empty until a USSD gateway is live, so it is
marked pending when there are no USSD offers in the window.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.config import get_settings
from app.db import Conn

# Pickups should finish within two hours of being requested.
COMPLETION_TARGET_MINUTES = 120


def _rate(part: int | None, whole: int | None) -> float | None:
    """A fraction in [0, 1], or None when there is nothing to divide."""
    if not whole:
        return None
    return round((part or 0) / whole, 3)


async def _rows(conn: Conn, sql: str, *params: Any) -> list[dict[str, Any]]:
    cur = await conn.execute(sql, params)
    return await cur.fetchall()


async def _one(conn: Conn, sql: str, *params: Any) -> dict[str, Any]:
    cur = await conn.execute(sql, params)
    row = await cur.fetchone()
    return row or {}


async def s1_confidence(conn: Conn, days: int) -> dict[str, Any]:
    """Classifier confidence over time, per declared plastic type."""
    by_type = await _rows(
        conn,
        """
        select coalesce(p.declared_type, 'unknown') as declared_type,
               count(*) as n,
               avg(v.confidence) as avg_confidence
          from engine.verification_decisions v
          join engine.pickup_requests p on p.id = v.pickup_id
         where v.stage = 'classifier' and v.confidence is not null
           and v.created_at >= now() - make_interval(days => %s)
         group by 1
         order by 1
        """,
        days,
    )
    trend = await _rows(
        conn,
        """
        select date_trunc('day', v.created_at)::date as day,
               count(*) as n,
               avg(v.confidence) as avg_confidence
          from engine.verification_decisions v
         where v.stage = 'classifier' and v.confidence is not null
           and v.created_at >= now() - make_interval(days => %s)
         group by 1
         order by 1
        """,
        days,
    )
    return {"by_type": by_type, "trend": trend}


async def s2_override(conn: Conn, days: int) -> dict[str, Any]:
    """Override rate per rider: rider decisions that went against the classifier."""
    by_rider = await _rows(
        conn,
        """
        select v.actor_id as rider_id,
               u.name as rider_name,
               count(*) as decisions,
               count(*) filter (where v.is_override) as overrides
          from engine.verification_decisions v
          left join engine.users u on u.id = v.actor_id
         where v.stage = 'rider' and v.is_override is not null
           and v.created_at >= now() - make_interval(days => %s)
         group by v.actor_id, u.name
         order by count(*) filter (where v.is_override) desc
        """,
        days,
    )
    for r in by_rider:
        r["rate"] = _rate(r["overrides"], r["decisions"])
    totals = await _one(
        conn,
        """
        select count(*) as decisions,
               count(*) filter (where is_override) as overrides
          from engine.verification_decisions
         where stage = 'rider' and is_override is not null
           and created_at >= now() - make_interval(days => %s)
        """,
        days,
    )
    return {
        "by_rider": by_rider,
        "overall_rate": _rate(totals.get("overrides"), totals.get("decisions")),
        "decisions": totals.get("decisions", 0),
    }


async def s3_false_rates(conn: Conn, days: int) -> dict[str, Any]:
    """False-accept rate on audited samples (MON-2, signal S3).

    Audit sampling draws auto-accepted pickups. A supervisor's audit verdict of
    'reject' on one is a false accept. We only sample auto-accepts, so this
    measures false accepts; false rejects would need auto-rejects to be sampled
    too, which is not done, so that rate stays null.
    """
    sampled = await _one(
        conn,
        """
        select count(distinct pickup_id) as n
          from engine.review_items
         where type = 'audit_sample'
           and created_at >= now() - make_interval(days => %s)
        """,
        days,
    )
    verdicts = await _one(
        conn,
        """
        with sampled as (
            select distinct pickup_id
              from engine.review_items
             where type = 'audit_sample'
               and created_at >= now() - make_interval(days => %s)
        ),
        latest as (
            select distinct on (v.pickup_id) v.pickup_id, v.decision
              from engine.verification_decisions v
              join sampled s on s.pickup_id = v.pickup_id
             where v.stage = 'supervisor'
             order by v.pickup_id, v.id desc
        )
        select count(*) as audited,
               count(*) filter (where decision = 'reject') as false_accepts
          from latest
        """,
        days,
    )
    audited = verdicts.get("audited", 0)
    false_accepts = verdicts.get("false_accepts", 0)
    return {
        "pending": sampled.get("n", 0) == 0,
        "sampled": sampled.get("n", 0),
        "audited": audited,
        "false_accepts": false_accepts,
        "false_rejects": None,
        "false_accept_rate": _rate(false_accepts, audited),
        "false_reject_rate": None,
        "note": "audit sampling covers auto-accepts, so it measures false accepts",
    }


async def s4_disputes(conn: Conn, days: int) -> dict[str, Any]:
    """Dispute rate and outcome, by rider and zone."""
    raised = await _one(
        conn,
        """
        select count(*) as n
          from engine.review_items
         where type = 'household_complaint'
           and created_at >= now() - make_interval(days => %s)
        """,
        days,
    )
    completed = await _one(
        conn,
        """
        select count(*) as n
          from engine.pickup_requests
         where completed_at is not null
           and completed_at >= now() - make_interval(days => %s)
        """,
        days,
    )
    by_outcome = await _rows(
        conn,
        """
        select outcome, status, count(*) as n, sum(amount) as total_amount
          from engine.complaint_decisions
         where created_at >= now() - make_interval(days => %s)
         group by outcome, status
         order by outcome, status
        """,
        days,
    )
    by_zone = await _rows(
        conn,
        """
        select p.zone_id,
               count(*) as disputes
          from engine.review_items r
          join engine.pickup_requests p on p.id = r.pickup_id
         where r.type = 'household_complaint'
           and r.created_at >= now() - make_interval(days => %s)
         group by p.zone_id
         order by disputes desc
        """,
        days,
    )
    return {
        "raised": raised.get("n", 0),
        "completed": completed.get("n", 0),
        "rate": _rate(raised.get("n"), completed.get("n")),
        "by_outcome": by_outcome,
        "by_zone": by_zone,
    }


async def s5_delivery(conn: Conn, days: int) -> dict[str, Any]:
    """SMS delivery and USSD response rates."""
    sms = await _one(
        conn,
        """
        select count(*) as sent,
               count(*) filter (where status = 'delivered') as delivered,
               count(*) filter (where status = 'failed') as failed,
               count(*) filter (where status in ('sent', 'unknown')) as unconfirmed
          from engine.notifications
         where channel = 'sms'
           and created_at >= now() - make_interval(days => %s)
        """,
        days,
    )
    ussd = await _one(
        conn,
        """
        select count(*) as offers,
               count(*) filter (where responded_at is not null) as responded,
               count(*) filter (where response = 'accepted') as accepted
          from engine.dispatch_offers
         where channel = 'ussd'
           and sent_at >= now() - make_interval(days => %s)
        """,
        days,
    )
    return {
        "sms": {
            "sent": sms.get("sent", 0),
            "delivered": sms.get("delivered", 0),
            "failed": sms.get("failed", 0),
            "unconfirmed": sms.get("unconfirmed", 0),
            "delivery_rate": _rate(sms.get("delivered"), sms.get("sent")),
        },
        "ussd": {
            "pending": not ussd.get("offers"),
            "offers": ussd.get("offers", 0),
            "responded": ussd.get("responded", 0),
            "accepted": ussd.get("accepted", 0),
            "response_rate": _rate(ussd.get("responded"), ussd.get("offers")),
        },
    }


async def s6_completion(conn: Conn, days: int) -> dict[str, Any]:
    """Time from request to completion, against the two-hour target."""
    overall = await _one(
        conn,
        """
        select count(*) as completed,
               percentile_cont(0.5) within group (
                 order by extract(epoch from (completed_at - requested_at)) / 60.0
               ) as median_minutes,
               count(*) filter (
                 where completed_at - requested_at > make_interval(mins => %s)
               ) as over_target
          from engine.pickup_requests
         where completed_at is not null
           and completed_at >= now() - make_interval(days => %s)
        """,
        COMPLETION_TARGET_MINUTES,
        days,
    )
    by_zone = await _rows(
        conn,
        """
        select zone_id,
               count(*) as completed,
               percentile_cont(0.5) within group (
                 order by extract(epoch from (completed_at - requested_at)) / 60.0
               ) as median_minutes,
               count(*) filter (
                 where completed_at - requested_at > make_interval(mins => %s)
               ) as over_target
          from engine.pickup_requests
         where completed_at is not null
           and completed_at >= now() - make_interval(days => %s)
         group by zone_id
         order by zone_id
        """,
        COMPLETION_TARGET_MINUTES,
        days,
    )
    trend = await _rows(
        conn,
        """
        select date_trunc('day', completed_at)::date as day,
               count(*) as completed,
               percentile_cont(0.5) within group (
                 order by extract(epoch from (completed_at - requested_at)) / 60.0
               ) as median_minutes
          from engine.pickup_requests
         where completed_at is not null
           and completed_at >= now() - make_interval(days => %s)
         group by 1
         order by 1
        """,
        days,
    )
    completed = overall.get("completed", 0)
    median = overall.get("median_minutes")
    return {
        "target_minutes": COMPLETION_TARGET_MINUTES,
        "completed": completed,
        "median_minutes": round(median, 1) if median is not None else None,
        "over_target": overall.get("over_target", 0),
        "over_target_rate": _rate(overall.get("over_target"), completed),
        "by_zone": by_zone,
        "trend": trend,
    }


async def flags(conn: Conn, days: int) -> dict[str, Any]:
    """Collusion and fast-completion flags (MON-4, threat model T8). These are
    statistical: a single pickup looks fine, the pattern across many does not."""
    settings = get_settings()
    repeat_pairings = await _rows(
        conn,
        """
        select p.household_id,
               p.assigned_rider_id as rider_id,
               u.name as rider_name,
               count(*) as pickups
          from engine.pickup_requests p
          join engine.riders r on r.id = p.assigned_rider_id
          left join engine.users u on u.id = r.user_id
         where p.completed_at is not null
           and p.completed_at >= now() - make_interval(days => %s)
         group by p.household_id, p.assigned_rider_id, u.name
        having count(*) >= %s
         order by count(*) desc
        """,
        days,
        settings.collusion_min_pairings,
    )
    fast_completions = await _rows(
        conn,
        """
        select p.id as pickup_id,
               p.household_id,
               p.assigned_rider_id as rider_id,
               round((extract(epoch from (p.completed_at - p.requested_at)) / 60.0)::numeric, 1)
                 as minutes,
               p.completed_at
          from engine.pickup_requests p
         where p.completed_at is not null
           and p.completed_at >= now() - make_interval(days => %s)
           and p.completed_at - p.requested_at < make_interval(mins => %s)
         order by p.completed_at desc
         limit 50
        """,
        days,
        settings.fast_completion_minutes,
    )
    return {
        "min_pairings": settings.collusion_min_pairings,
        "fast_under_minutes": settings.fast_completion_minutes,
        "repeat_pairings": repeat_pairings,
        "fast_completions": fast_completions,
    }


async def engine_health(conn: Conn, last_tick_at: datetime | None) -> dict[str, Any]:
    """Last tick, job-queue backlog, and jobs that have hit an error."""
    jobs = await _one(
        conn,
        """
        select count(*) filter (
                 where done_at is null and failed_at is null and run_at <= now()
               ) as pending,
               count(*) filter (where failed_at is not null) as failed,
               count(*) filter (
                 where last_error is not null and done_at is null and failed_at is null
               ) as in_error
          from engine.jobs
        """,
    )
    return {
        "last_tick_at": last_tick_at.isoformat() if last_tick_at else None,
        "pending_jobs": jobs.get("pending", 0),
        "failed_jobs": jobs.get("failed", 0),
        "jobs_in_error": jobs.get("in_error", 0),
    }


@dataclass
class Dashboard:
    window_days: int
    last_tick_at: datetime | None


async def recent_events(conn: Conn, days: int, *, limit: int = 100) -> list[dict[str, Any]]:
    """The newest rows of the append-only event log, for a detailed activity
    feed alongside the aggregate signals (MON-1). Read-only, newest first."""
    rows = await _rows(
        conn,
        """
        select occurred_at, name, actor_type, pickup_id, payload
          from engine.events
         where occurred_at >= now() - make_interval(days => %s)
         order by occurred_at desc
         limit %s
        """,
        days,
        limit,
    )
    return [
        {
            "at": r["occurred_at"],
            "name": r["name"],
            "actor": r["actor_type"],
            "pickup_id": str(r["pickup_id"]) if r["pickup_id"] else None,
            "payload": r["payload"] or {},
        }
        for r in rows
    ]


async def dashboard(
    conn: Conn, *, window_days: int, last_tick_at: datetime | None
) -> dict[str, Any]:
    """The whole monitoring payload for the supervisor console (MON-1)."""
    return {
        "window_days": window_days,
        "s1_confidence": await s1_confidence(conn, window_days),
        "s2_override": await s2_override(conn, window_days),
        "s3_false_rates": await s3_false_rates(conn, window_days),
        "s4_disputes": await s4_disputes(conn, window_days),
        "s5_delivery": await s5_delivery(conn, window_days),
        "s6_completion": await s6_completion(conn, window_days),
        "flags": await flags(conn, window_days),
        "engine_health": await engine_health(conn, last_tick_at),
        "activity": await recent_events(conn, window_days),
    }
