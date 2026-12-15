"""Demo mode (DEMO-1, DEMO-2, DEMO-3).

Demo mode simulates payment and auto-assigns the best available rider, so the
household flow completes end to end for pilots and testers. These drive a
refuse pickup through payment and dispatch with the flag on, and check the
normal offer-and-accept path is untouched with it off.
"""

from tests.flow import HOME, offset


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
