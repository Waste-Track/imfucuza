"""Demo mode (DEMO-1 through DEMO-8).

Demo mode simulates payment and auto-assigns the best available rider, so the
household flow completes end to end for pilots and testers. These drive a
refuse pickup through payment and dispatch with the flag on, and check the
normal offer-and-accept path is untouched with it off. They also cover the two
things that make the demo work wherever a tester stands: dispatch ignoring the
freshness and distance gates (DEMO-5), and the leaderboard falling back to a
populated zone when the home is in none (DEMO-6).
"""

from random import random
from uuid import uuid4

from tests.flow import HOME, Actor, offset
from tests.test_rewards import board, neighbour, nick
from tests.test_rider_application import apply as apply_as_rider


def _enable_demo(world, monkeypatch) -> None:
    """Turn demo mode on for a test that uses the shared world fixture: set the
    flag and swap in the auto-confirming payment provider."""
    from app import services
    from app.adapters.fakes import DemoPaymentProvider
    from app.config import get_settings

    monkeypatch.setenv("DEMO_MODE", "true")
    get_settings.cache_clear()
    services.get().payments = DemoPaymentProvider()


def test_demo_confirms_payment_without_real_money(world, monkeypatch):
    """DEMO-1: paying in demo mode settles at once, moving the pickup past
    awaiting payment, with the collection recorded as succeeded."""
    _enable_demo(world, monkeypatch)
    household = world.household()
    pickup_id = world.request_pickup(household)

    response = world.client.post(
        f"/v1/pickups/{pickup_id}/payment",
        headers=household.headers,
        json={"network": "mtn"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "succeeded"

    world.tick()

    assert world.status(pickup_id) != "awaiting_payment"
    collection = world.db.one(
        "select status from engine.payments where pickup_id = %s and direction = 'collection'",
        pickup_id,
    )
    assert collection["status"] == "succeeded"


def test_demo_assigns_the_best_available_rider(world, monkeypatch):
    """DEMO-2: a paid pickup is assigned to an available rider at once, through
    the offer-accepted transition, with no rider action."""
    _enable_demo(world, monkeypatch)
    household = world.household()
    rider = world.rider(offset(HOME, 300))
    pickup_id = world.request_pickup(household)

    world.client.post(
        f"/v1/pickups/{pickup_id}/payment",
        headers=household.headers,
        json={"network": "mtn"},
    )
    world.tick()

    assert world.status(pickup_id) == "assigned"
    pickup = world.db.one(
        "select assigned_rider_id from engine.pickup_requests where id = %s", pickup_id
    )
    assert pickup["assigned_rider_id"] is not None
    offer = world.db.one(
        "select response from engine.dispatch_offers where pickup_id = %s", pickup_id
    )
    assert offer["response"] == "accepted"
    # The rider was never sent an offer to accept.
    assert world.client.get("/v1/riders/me/offers", headers=rider.headers).json() == []


def test_demo_checkout_tells_the_web_app_to_skip_paystack(world, monkeypatch):
    """DEMO-4: the checkout response reports demo mode, so the web app confirms
    directly instead of opening the Paystack window."""
    _enable_demo(world, monkeypatch)
    household = world.household()
    pickup_id = world.request_pickup(household)

    response = world.client.post(f"/v1/pickups/{pickup_id}/checkout", headers=household.headers)
    assert response.status_code == 200, response.text
    assert response.json()["demo"] is True


def test_checkout_is_not_demo_by_default(world):
    """DEMO-3: with demo mode off, checkout does not flag demo, so the web app
    opens the real Paystack window."""
    household = world.household()
    pickup_id = world.request_pickup(household)

    response = world.client.post(f"/v1/pickups/{pickup_id}/checkout", headers=household.headers)
    assert response.status_code == 200, response.text
    assert response.json()["demo"] is False


def test_without_demo_a_rider_must_accept(world):
    """DEMO-3: with demo mode off (the default), a paid pickup is offered to a
    rider who must accept; it is not assigned on its own."""
    household = world.household()
    world.rider(offset(HOME, 300))
    pickup_id = world.request_pickup(household)
    world.pay(household, pickup_id)
    world.tick()

    assert world.status(pickup_id) == "offered"
    offer = world.db.one(
        "select response from engine.dispatch_offers where pickup_id = %s", pickup_id
    )
    assert offer["response"] is None


def test_demo_assigns_a_far_rider_with_a_stale_fix(world, monkeypatch):
    """DEMO-5: in demo mode dispatch ignores the GPS-freshness and distance
    gates, so a rider far outside the dispatch radius with a stale fix is still
    assigned. Without the relaxation this rider is filtered and nothing happens."""
    _enable_demo(world, monkeypatch)
    household = world.household()
    rider = world.rider(offset(HOME, 20_000))  # 20 km north, well beyond the 5 km radius
    rider_id = world.db.one(
        "select r.id from engine.riders r join engine.users u on u.id = r.user_id"
        " where u.auth_user_id = %s",
        rider.sub,
    )["id"]
    # Age the only fix past the GPS-freshness window.
    world.db.run(
        "update engine.rider_locations set received_at = now() - interval '2 hours',"
        " reported_at = now() - interval '2 hours' where rider_id = %s",
        rider_id,
    )

    pickup_id = world.request_pickup(household)
    world.client.post(
        f"/v1/pickups/{pickup_id}/payment", headers=household.headers, json={"network": "mtn"}
    )
    world.tick()

    assert world.status(pickup_id) == "assigned"
    assigned = world.db.one(
        "select assigned_rider_id from engine.pickup_requests where id = %s", pickup_id
    )["assigned_rider_id"]
    assert assigned == rider_id


def test_demo_shows_a_board_for_a_home_outside_every_zone(world, monkeypatch):
    """DEMO-6: a home in no zone gets no board normally, but in demo mode falls
    back to the liveliest seeded zone, so testers always see other people."""
    # A zone of our own with an opted-in household that earned points this month,
    # built with demo off so the rider accepts the job the normal way.
    centre = (6.5 + random(), -1.5 - random())
    zone_id = world.db.one(
        "insert into engine.zones (name, lat, lng, radius_m, ussd_index)"
        " select %s, %s, %s, 800, coalesce(max(ussd_index), 0) + 1 from engine.zones"
        " returning id",
        f"Demo zone {uuid4().hex[:8]}",
        *centre,
    )["id"]
    try:
        rider = world.rider(offset(centre, 300))
        neighbour(world, centre, rider, 100, nick("Ama"))  # opted in, with points

        nowhere = world.household((9.5, 0.5))  # far outside every zone
        # Off (the default): no zone, so the board is a 404.
        assert world.client.get("/v1/leaderboard", headers=nowhere.headers).status_code == 404

        _enable_demo(world, monkeypatch)

        assert board(world, nowhere)["top"], "demo should fall back to a populated board"
    finally:
        # Households left here would otherwise join whichever zone is nearest next.
        world.db.run(
            "update engine.households h set lat = null, lng = null"
            " where engine.household_zone(h) = %s",
            zone_id,
        )
        world.db.run("delete from engine.zones where id = %s", zone_id)


def test_demo_approves_a_rider_signup_on_the_spot(world, monkeypatch):
    """DEMO-7: in demo mode a rider who signs up is approved at once, so they go
    on duty with no supervisor step. Normally the application waits as pending."""
    _enable_demo(world, monkeypatch)
    rider = Actor()

    response = apply_as_rider(world, rider)

    assert response.status_code == 201, response.text
    assert response.json()["status"] == "active"
    me = world.client.get("/v1/me", headers=rider.headers).json()
    assert (me["role"], me["status"]) == ("rider", "active")
    # Approved, so they can go on duty right away, which a pending rider cannot.
    duty = world.client.put("/v1/riders/me/duty", headers=rider.headers, json={"on_duty": True})
    assert duty.status_code == 200, duty.text


def test_demo_sends_every_pickup_to_the_pinned_rider(world, monkeypatch):
    """DEMO-8: with DEMO_RIDER_PHONE set, every pickup goes to that rider, even
    off duty, far away and already on a job, ahead of a nearer rider."""
    pinned = world.rider(offset(HOME, 20_000))
    world.rider(offset(HOME, 200))
    world.db.run(
        "update engine.riders set on_duty = false where user_id ="
        " (select id from engine.users where phone_e164 = %s)",
        pinned.phone,
    )
    monkeypatch.setenv("DEMO_RIDER_PHONE", pinned.phone.lstrip("+"))
    _enable_demo(world, monkeypatch)
    pinned_id = world.db.one(
        "select r.id from engine.riders r join engine.users u on u.id = r.user_id"
        " where u.phone_e164 = %s",
        pinned.phone,
    )["id"]

    assigned = []
    for _ in range(2):
        household = world.household()
        pickup_id = world.request_pickup(household)
        world.client.post(
            f"/v1/pickups/{pickup_id}/payment", headers=household.headers, json={"network": "mtn"}
        )
        world.tick()
        assigned.append(
            world.db.one(
                "select assigned_rider_id from engine.pickup_requests where id = %s", pickup_id
            )["assigned_rider_id"]
        )

    assert assigned == [pinned_id, pinned_id]
