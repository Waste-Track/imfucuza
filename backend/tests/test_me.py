from tests.flow import CONSENT, HOME, Actor


def test_a_new_phone_has_no_role_yet(world):
    response = world.client.get("/v1/me", headers=Actor().headers)

    assert response.status_code == 200
    body = response.json()
    assert body["role"] is None
    assert body["household_id"] is None
    assert body["consent_version"] == CONSENT
    assert body["refuse_fee_pesewas"] > 0


def test_a_registered_household_is_told_its_role(world):
    household = world.household()

    body = world.client.get("/v1/me", headers=household.headers).json()

    assert body["role"] == "household"
    assert body["user_id"] is not None
    assert body["household_id"] is not None
    assert body["rider_id"] is None


def test_a_rider_signing_in_for_the_first_time_is_linked(world):
    rider = world.rider(HOME)

    body = world.client.get("/v1/me", headers=rider.headers).json()

    assert body["role"] == "rider"
    assert body["name"] == "Kofi"
    assert body["rider_id"] is not None
    assert body["on_duty"] is True


def _household_without_location(world) -> Actor:
    actor = Actor()
    response = world.client.put(
        "/v1/households/me", headers=actor.headers, json={"consent_version": CONSENT}
    )
    assert response.status_code == 200, response.text
    return actor


def test_acc7_me_says_whether_the_home_location_is_saved(world):
    with_home = world.household()
    without_home = _household_without_location(world)

    assert world.client.get("/v1/me", headers=with_home.headers).json()["home_location_saved"]
    body = world.client.get("/v1/me", headers=without_home.headers).json()
    assert body["home_location_saved"] is False


def test_acc7_a_household_can_save_its_home_location_later(world):
    household = _household_without_location(world)
    refused = world.client.post(
        "/v1/pickups",
        headers={**household.headers, "idempotency-key": "acc7-before"},
        json={"offering": "refuse"},
    )
    assert refused.status_code == 422
    assert "home location" in refused.json()["detail"]

    saved = world.client.put(
        "/v1/households/me/location",
        headers=household.headers,
        json={"lat": HOME[0], "lng": HOME[1]},
    )

    assert saved.status_code == 200, saved.text
    assert world.client.get("/v1/me", headers=household.headers).json()["home_location_saved"]
    pickup = world.client.post(
        "/v1/pickups",
        headers={**household.headers, "idempotency-key": "acc7-after"},
        json={"offering": "refuse"},
    )
    assert pickup.status_code == 201, pickup.text


def test_acc7_only_a_household_can_save_a_home_location(world):
    rider = world.rider(HOME)

    response = world.client.put(
        "/v1/households/me/location", headers=rider.headers, json={"lat": HOME[0], "lng": HOME[1]}
    )

    assert response.status_code == 403


def test_acc7_a_home_location_must_be_a_real_point(world):
    household = world.household()

    response = world.client.put(
        "/v1/households/me/location", headers=household.headers, json={"lat": 91, "lng": 0}
    )

    assert response.status_code == 422
