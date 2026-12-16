"""A rider hands a job back before the PIN (RDR-7), and it goes back to dispatch (DSP-7)."""

from uuid import UUID

from app.adapters.base import Verdict, VerdictReason
from app.config import Settings
from tests.flow import HOME, Actor, offset


def rider_id(world, rider: Actor) -> UUID:
    return world.db.one(
        "select r.id from engine.riders r join engine.users u on u.id = r.user_id"
        " where u.phone_e164 = %s",
        rider.phone,
    )["id"]


def accept(world, rider: Actor) -> None:
    offer = world.open_offer(rider)
    world.client.post(f"/v1/offers/{offer['id']}/accept", headers=rider.headers)


def cancel(world, rider: Actor, pickup_id: UUID, reason: str = "vehicle_problem"):
    return world.client.post(
        f"/v1/pickups/{pickup_id}/rider-cancel", headers=rider.headers, json={"reason": reason}
    )


def offers(world, rider: Actor) -> list:
    return world.client.get("/v1/riders/me/offers", headers=rider.headers).json()


def test_rdr7_dsp7_cancelled_job_goes_to_another_rider(world):
    household = world.household()
    first = world.rider(offset(HOME, 300))
    pickup_id = world.paid_pickup(household)
    accept(world, first)
    second = world.rider(offset(HOME, 900))

    response = cancel(world, first, pickup_id, "too_far")
    world.tick()

    assert response.json() == {"status": "pending_dispatch"}
    assert offers(world, first) == []
    assert world.open_offer(second)
    assert "can't make it" in world.sms.messages_to(household.phone)[-1]
    assert world.payments.refunds == []
    logged = world.db.one(
        "select payload from engine.events"
        " where pickup_id = %s and name = 'pickup.rider_cancelled'",
        pickup_id,
    )["payload"]
    assert logged["reason"] == "too_far"
    assert logged["rider_id"] == str(rider_id(world, first))


def test_rdr7_a_reason_is_required(world):
    household, rider = world.household(), world.rider(offset(HOME, 300))
    pickup_id = world.paid_pickup(household)
    accept(world, rider)

    missing = world.client.post(
        f"/v1/pickups/{pickup_id}/rider-cancel", headers=rider.headers, json={}
    )
    unknown = cancel(world, rider, pickup_id, "bored")

    assert missing.status_code == 422
    assert unknown.status_code == 422
    assert world.status(pickup_id) == "assigned"


def test_rdr7_a_rider_can_cancel_after_arriving(world):
    household, rider = world.household(), world.rider(offset(HOME, 300))
    pickup_id = world.paid_pickup(household)
    accept(world, rider)
    world.arrive(rider, pickup_id)

    response = cancel(world, rider, pickup_id, "emergency")

    assert response.json() == {"status": "pending_dispatch"}
    assert world.db.one(
        "select assigned_rider_id, arrived_at from engine.pickup_requests where id = %s",
        pickup_id,
    ) == {"assigned_rider_id": None, "arrived_at": None}


def test_rdr7_no_cancel_once_the_pin_step_has_started(world):
    household, rider = world.household(), world.rider(offset(HOME, 300))
    pickup_id = world.paid_pickup(household)
    world.deliver_and_collect(household, rider, pickup_id)

    response = cancel(world, rider, pickup_id)

    assert response.status_code == 409
    assert world.status(pickup_id) == "awaiting_pin"


def test_rdr7_only_the_assigned_rider_can_cancel(world):
    household, rider = world.household(), world.rider(offset(HOME, 300))
    pickup_id = world.paid_pickup(household)
    accept(world, rider)
    stranger = world.rider(offset(HOME, 600))

    assert cancel(world, stranger, pickup_id).status_code == 404
    assert world.status(pickup_id) == "assigned"


def test_rdr7_cancel_during_rider_review_clears_the_visit(world):
    household, rider = world.household(), world.rider(offset(HOME, 300))
    pickup_id = world.plastic_pickup(household)
    world.classifier.answer(Verdict.UNCERTAIN, 0.6, VerdictReason.OK)
    world.weigh_at_the_door(rider, pickup_id)
    assert world.status(pickup_id) == "rider_review"

    response = cancel(world, rider, pickup_id)
    world.tick()

    assert response.json() == {"status": "pending_dispatch"}
    assert world.db.one(
        "select weight_g, points_due, rider_pay_pesewas, verification_outcome"
        " from engine.pickup_requests where id = %s",
        pickup_id,
    ) == {
        "weight_g": None,
        "points_due": None,
        "rider_pay_pesewas": None,
        "verification_outcome": "none",
    }
    # Its review timer is stale, so it can't move the pickup on.
    world.make_due("verification.rider_timeout")
    world.tick()
    assert world.status(pickup_id) == "pending_dispatch"


def test_dsp7_a_late_cancel_gets_a_fresh_window(world):
    household, rider = world.household(), world.rider(offset(HOME, 300))
    pickup_id = world.paid_pickup(household)
    accept(world, rider)
    world.db.run(
        "update engine.pickup_requests set paid_at = now() - interval '40 minutes' where id = %s",
        pickup_id,
    )

    cancel(world, rider, pickup_id)
    world.tick()
    assert world.status(pickup_id) == "pending_dispatch"

    # The first window's timer no longer ends the pickup.
    world.db.run(
        "update engine.jobs set run_at = now() where dedupe_key = %s",
        f"dispatch-expire:{pickup_id}",
    )
    world.tick()
    assert world.status(pickup_id) == "pending_dispatch"

    # The new window's timer does, with the usual refund (DSP-3).
    world.make_due("dispatch.expire")
    world.tick()
    assert world.status(pickup_id) == "expired"
    assert len(world.payments.refunds) == 1


def test_dsp7_a_cancelling_rider_is_never_offered_the_job_again(world):
    """Threat model T16: even a rider a supervisor assigned, so with no offer on record."""
    household = world.household()
    pickup_id = world.paid_pickup(household)
    rider = world.rider(offset(HOME, 300))
    world.client.post(
        f"/v1/admin/pickups/{pickup_id}/assign",
        headers=world.supervisor().headers,
        json={"rider_id": str(rider_id(world, rider))},
    )

    cancel(world, rider, pickup_id)
    world.make_due("dispatch.next")
    world.tick()

    assert offers(world, rider) == []
    assert world.status(pickup_id) == "pending_dispatch"


def test_plastic_cap_defaults_to_five_a_day():
    assert Settings(environment="local").plastic_pickups_per_day == 5
