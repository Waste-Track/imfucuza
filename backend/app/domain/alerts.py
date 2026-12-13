"""Pilot monitoring alerts (MON-3).

Only the slow-day alert runs in the Engine: when the typical pickup took longer
than the two-hour target over the last day, a supervisor gets an SMS. Supabase
Cron enqueues one `monitoring.completion_alert` job a day; the tick drains it.

The ticks-stopped alert is not here. The check would run inside a tick, so a dead
scheduler would silence the very thing meant to catch it. An external monitor
watches `/health`'s `last_tick_at` instead (see backend/README).
"""

from typing import Any

from app import jobs, services
from app.config import get_settings
from app.db import Conn
from app.domain import events, monitoring

# How far back the slow-day alert looks.
ALERT_WINDOW_HOURS = 24


async def completion_breach(conn: Conn) -> dict[str, Any] | None:
    """The last day's completion stats when the median passed the two-hour
    target over enough pickups to be systemic, else None."""
    settings = get_settings()
    cur = await conn.execute(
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
           and completed_at >= now() - make_interval(hours => %s)
        """,
        (monitoring.COMPLETION_TARGET_MINUTES, ALERT_WINDOW_HOURS),
    )
    row = await cur.fetchone()
    if (
        not row
        or row["completed"] < settings.completion_alert_min_pickups
        or row["median_minutes"] is None
        or row["median_minutes"] <= monitoring.COMPLETION_TARGET_MINUTES
    ):
        return None
    return {
        "completed": row["completed"],
        "median_minutes": round(row["median_minutes"], 1),
        "over_target": row["over_target"],
    }


@jobs.handler("monitoring.completion_alert")
async def _completion_alert_job(conn: Conn, payload: dict) -> None:
    breach = await completion_breach(conn)
    if breach is None:
        return
    await events.record(conn, "alert.completion_slow", actor_type="system", payload=breach)
    phone = get_settings().supervisor_alert_phone
    if not phone:
        return
    text = (
        f"Imfucuza alert: pickups are slow. Median {breach['median_minutes']:.0f} min over the "
        f"last day (target {monitoring.COMPLETION_TARGET_MINUTES}), "
        f"{breach['over_target']} of {breach['completed']} over target."
    )
    await services.get().sms.send(phone, text)
