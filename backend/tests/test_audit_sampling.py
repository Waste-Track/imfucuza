"""Audit sampling and the audit verdict (MON-2, feeding signal S3).

A share of auto-accepted plastic goes to the review queue. A supervisor's audit
verdict of 'reject' on a sampled pickup is a false accept, which S3 reports. The
sampling rate is set to 1 or 0 here so the tests are deterministic.
"""

from app.config import get_settings
from tests.flow import HOME, offset


def _auto_accepted_pickup(world):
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
    return pickup_id


def _audit_count(world, pickup_id) -> int:
    return world.db.one(
        "select count(*) as n from engine.review_items"
        " where pickup_id = %s and type = 'audit_sample'",
        pickup_id,
    )["n"]


def test_an_auto_accept_is_drawn_for_audit(world, monkeypatch):
    monkeypatch.setenv("AUDIT_SAMPLE_RATE", "1")
    get_settings.cache_clear()
    pickup_id = _auto_accepted_pickup(world)
    assert _audit_count(world, pickup_id) == 1


def test_nothing_is_sampled_when_the_rate_is_zero(world, monkeypatch):
    monkeypatch.setenv("AUDIT_SAMPLE_RATE", "0")
    get_settings.cache_clear()
    pickup_id = _auto_accepted_pickup(world)
    assert _audit_count(world, pickup_id) == 0


def test_an_audit_verdict_feeds_the_false_accept_rate(world, monkeypatch):
    monkeypatch.setenv("AUDIT_SAMPLE_RATE", "1")
    get_settings.cache_clear()
    supervisor = world.supervisor()
    pickup_id = _auto_accepted_pickup(world)

    verdict = world.client.post(
        f"/v1/admin/pickups/{pickup_id}/audit",
        headers=supervisor.headers,
        json={"agree": False, "note": "looks like contamination"},
    )
    assert verdict.status_code == 200, verdict.text
    assert verdict.json() == {"decision": "reject"}

    s3 = world.client.get("/v1/admin/metrics", headers=supervisor.headers).json()["s3_false_rates"]
    assert s3["pending"] is False
    assert s3["audited"] >= 1
    assert s3["false_accepts"] >= 1
    assert s3["false_accept_rate"] is not None


def test_audit_verdict_needs_a_supervisor(world):
    household = world.household()
    response = world.client.post(
        f"/v1/admin/pickups/{household.sub}/audit",
        headers=household.headers,
        json={"agree": True, "note": "not allowed"},
    )
    assert response.status_code == 403


def test_audit_verdict_on_a_pickup_with_no_sample_is_not_found(world, monkeypatch):
    monkeypatch.setenv("AUDIT_SAMPLE_RATE", "0")
    get_settings.cache_clear()
    supervisor = world.supervisor()
    pickup_id = _auto_accepted_pickup(world)
    response = world.client.post(
        f"/v1/admin/pickups/{pickup_id}/audit",
        headers=supervisor.headers,
        json={"agree": True, "note": "no sample here"},
    )
    assert response.status_code == 404
