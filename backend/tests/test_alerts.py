"""Pilot monitoring alerts (MON-3): the slow-day SMS alert.

Recent completions are forced slow with a direct update so the breach is
deterministic on the shared test database, rather than depending on timing.
"""

from app.config import get_settings
from tests.flow import HOME, offset

ALERT_PHONE = "+233200000999"


def _complete_a_pickup(world):
    household = world.household()
    rider = world.rider(offset(HOME, 300))
    pickup_id = world.plastic_pickup(household, "pet")
    world.weigh_at_the_door(rider, pickup_id, weight_g=4200)
    world.client.post(
        f"/v1/pickups/{pickup_id}/confirm",
        headers=household.headers,
        json={"pin": world.pin_sent_to(household)},
    )
    return pickup_id


def _make_recent_completions_slow(world):
    world.db.run(
        "update engine.pickup_requests set requested_at = completed_at - interval '3 hours'"
        " where completed_at is not null and completed_at >= now() - interval '24 hours'"
    )


def _run_alert(world):
    world.db.run("insert into engine.jobs (kind) values ('monitoring.completion_alert')")
    world.tick()


def _alert_events(world) -> int:
    return world.db.one(
        "select count(*) as n from engine.events where name = 'alert.completion_slow'"
    )["n"]


def test_a_slow_day_alerts_a_supervisor(world, monkeypatch):
    _complete_a_pickup(world)
    _make_recent_completions_slow(world)
    monkeypatch.setenv("SUPERVISOR_ALERT_PHONE", ALERT_PHONE)
    monkeypatch.setenv("COMPLETION_ALERT_MIN_PICKUPS", "1")
    get_settings.cache_clear()
    _run_alert(world)
    messages = world.sms.messages_to(ALERT_PHONE)
    assert messages and "slow" in messages[-1]


def test_no_alert_without_enough_pickups(world, monkeypatch):
    _complete_a_pickup(world)
    _make_recent_completions_slow(world)
    monkeypatch.setenv("SUPERVISOR_ALERT_PHONE", ALERT_PHONE)
    monkeypatch.setenv("COMPLETION_ALERT_MIN_PICKUPS", "100000")
    get_settings.cache_clear()
    _run_alert(world)
    assert world.sms.messages_to(ALERT_PHONE) == []


def test_breach_is_logged_even_without_a_phone(world, monkeypatch):
    _complete_a_pickup(world)
    _make_recent_completions_slow(world)
    monkeypatch.setenv("SUPERVISOR_ALERT_PHONE", "")
    monkeypatch.setenv("COMPLETION_ALERT_MIN_PICKUPS", "1")
    get_settings.cache_clear()
    before = _alert_events(world)
    _run_alert(world)
    assert _alert_events(world) == before + 1
    assert world.sms.messages_to(ALERT_PHONE) == []
