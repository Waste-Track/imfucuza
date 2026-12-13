"""Pilot monitoring dashboard (MON-1).

The shape test exercises every signal query against the real database, which is
the main thing worth proving for read-only aggregation. The flow test drives one
plastic pickup to completion and checks it moves the signals it should.
"""

from app.config import get_settings
from tests.flow import HOME, offset


def _s1_total(metrics: dict) -> int:
    return sum(row["n"] for row in metrics["s1_confidence"]["by_type"])


def test_metrics_needs_a_supervisor(world):
    household = world.household()
    response = world.client.get("/v1/admin/metrics", headers=household.headers)
    assert response.status_code == 403


def test_metrics_returns_every_signal(world):
    supervisor = world.supervisor()
    response = world.client.get("/v1/admin/metrics", headers=supervisor.headers)
    assert response.status_code == 200, response.text
    metrics = response.json()
    for key in (
        "s1_confidence",
        "s2_override",
        "s3_false_rates",
        "s4_disputes",
        "s5_delivery",
        "s6_completion",
        "flags",
        "engine_health",
        "activity",
    ):
        assert key in metrics, key
    assert metrics["window_days"] == 14
    assert isinstance(metrics["activity"], list)
    assert "pending" in metrics["s3_false_rates"]
    assert set(metrics["s5_delivery"]) == {"sms", "ussd"}
    assert "pending_jobs" in metrics["engine_health"]


def test_window_days_is_bounded(world):
    supervisor = world.supervisor()
    assert (
        world.client.get(
            "/v1/admin/metrics", headers=supervisor.headers, params={"window_days": 0}
        ).status_code
        == 422
    )
    assert (
        world.client.get(
            "/v1/admin/metrics", headers=supervisor.headers, params={"window_days": 7}
        ).status_code
        == 200
    )


def test_a_completed_pickup_shows_up_in_the_signals(world):
    supervisor = world.supervisor()
    before = world.client.get("/v1/admin/metrics", headers=supervisor.headers).json()

    household = world.household()
    rider = world.rider(offset(HOME, 300))
    pickup_id = world.plastic_pickup(household, "pet")
    world.weigh_at_the_door(rider, pickup_id, weight_g=4200)
    done = world.client.post(
        f"/v1/pickups/{pickup_id}/confirm",
        headers=household.headers,
        json={"pin": world.pin_sent_to(household)},
    )
    assert done.status_code == 200, done.text
    assert done.json() == {"status": "completed"}

    after = world.client.get("/v1/admin/metrics", headers=supervisor.headers).json()
    # S6: at least this pickup now counts as completed.
    assert after["s6_completion"]["completed"] >= before["s6_completion"]["completed"] + 1
    # S1: the classifier logged a confidence reading for it.
    assert _s1_total(after) > _s1_total(before)
    # S5: the run sent SMS to the household and rider.
    assert after["s5_delivery"]["sms"]["sent"] > before["s5_delivery"]["sms"]["sent"]


def test_flags_surface_fast_completions_and_repeat_pairings(world, monkeypatch):
    """MON-4: a fast completion and a household/rider pairing are flagged."""
    monkeypatch.setenv("COLLUSION_MIN_PAIRINGS", "1")
    monkeypatch.setenv("FAST_COMPLETION_MINUTES", "60")
    get_settings.cache_clear()
    supervisor = world.supervisor()
    household = world.household()
    rider = world.rider(offset(HOME, 300))
    pickup_id = world.plastic_pickup(household, "pet")
    world.weigh_at_the_door(rider, pickup_id, weight_g=4200)
    world.client.post(
        f"/v1/pickups/{pickup_id}/confirm",
        headers=household.headers,
        json={"pin": world.pin_sent_to(household)},
    )

    flags = world.client.get("/v1/admin/metrics", headers=supervisor.headers).json()["flags"]
    assert flags["min_pairings"] == 1
    assert str(pickup_id) in {f["pickup_id"] for f in flags["fast_completions"]}
    assert any(p["pickups"] >= 1 for p in flags["repeat_pairings"])


def test_activity_log_lists_recent_events(world):
    """MON-1: the dashboard carries a detailed activity feed, newest first."""
    supervisor = world.supervisor()
    household = world.household()
    world.plastic_pickup(household, "pet")

    activity = world.client.get("/v1/admin/metrics", headers=supervisor.headers).json()["activity"]
    assert len(activity) > 0
    first = activity[0]
    assert set(first) >= {"at", "name", "actor", "pickup_id", "payload"}
    assert any(e["name"] == "pickup.requested" for e in activity)
    stamps = [e["at"] for e in activity]
    assert stamps == sorted(stamps, reverse=True)
