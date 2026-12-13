"""Live pickup tracking (TRK-1, TRK-2).

Drives a refuse pickup from paid-and-finding through to a rider assigned, and
checks the tracking payload a household reads along the way.
"""

from tests.flow import HOME, offset


def test_tracking_needs_to_own_the_pickup(world):
    """TRK-1: another household cannot track someone else's pickup."""
    owner = world.household()
    world.rider(offset(HOME, 300))
    pickup_id = world.request_pickup(owner)
    world.pay(owner, pickup_id)

    stranger = world.household(offset(HOME, 2000))
    response = world.client.get(f"/v1/pickups/{pickup_id}/tracking", headers=stranger.headers)
    assert response.status_code == 404


def test_tracking_shows_nearby_riders_while_finding(world):
    """TRK-1, TRK-2: before a rider is assigned, the payload carries the pickup
    point and the nearby on-duty riders, and no single tracked rider."""
    household = world.household()
    world.rider(offset(HOME, 300))
    pickup_id = world.request_pickup(household)
    world.pay(household, pickup_id)

    body = world.client.get(f"/v1/pickups/{pickup_id}/tracking", headers=household.headers).json()
    assert body["rider"] is None
    assert body["pickup"]["lat"] == HOME[0] and body["pickup"]["lng"] == HOME[1]
    assert body["radius_m"] > 0
    assert len(body["riders_nearby"]) >= 1
    assert all(r["distance_m"] <= body["radius_m"] for r in body["riders_nearby"])


def test_tracking_follows_the_assigned_rider(world):
    """TRK-1, TRK-2: once a rider accepts, the payload carries that rider with a
    distance and a rough ETA, and stops listing the field of nearby riders."""
    household = world.household()
    rider = world.rider(offset(HOME, 300))
    pickup_id = world.request_pickup(household)
    world.pay(household, pickup_id)
    world.tick()
    offer = world.open_offer(rider)
    assert (
        world.client.post(f"/v1/offers/{offer['id']}/accept", headers=rider.headers).status_code
        == 200
    )

    body = world.client.get(f"/v1/pickups/{pickup_id}/tracking", headers=household.headers).json()
    assert body["riders_nearby"] == []
    assert body["rider"] is not None
    assert body["rider"]["distance_m"] >= 0
    assert body["rider"]["eta_minutes"] >= 1
    assert "lat" in body["rider"] and "lng" in body["rider"]
