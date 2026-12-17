from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import PrincipalDep
from app.config import get_settings
from app.db import ConnDep
from app.domain import people

router = APIRouter(prefix="/v1", tags=["account"])


class Me(BaseModel):
    # None until the signed-in phone registers as a household or a supervisor
    # registers it as a rider.
    role: str | None
    user_id: UUID | None
    name: str | None
    status: str | None
    household_id: UUID | None
    rider_id: UUID | None
    # Riders only.
    on_duty: bool | None
    # Households only: whether a pickup "at my home address" has a location to
    # go to (ACC-7).
    home_location_saved: bool | None = None
    # Notice versions a client must show before registering or joining the board.
    consent_version: str
    leaderboard_consent_version: str
    refuse_fee_pesewas: int


@router.get("/me")
async def me(conn: ConnDep, principal: PrincipalDep) -> Me:
    """Who the signed-in phone is, so an app can open the right screens."""
    settings = get_settings()
    user = await people.find_signed_in_user(conn, principal.auth_user_id, principal.phone)
    household_id = rider_id = on_duty = home_location_saved = None
    if user and user.role == "household":
        cur = await conn.execute(
            """
            select id, lat is not null and lng is not null as home_location_saved
              from engine.households where user_id = %s
            """,
            (user.id,),
        )
        row = await cur.fetchone()
        if row:
            household_id, home_location_saved = row["id"], row["home_location_saved"]
    elif user and user.role == "rider":
        cur = await conn.execute(
            "select id, on_duty from engine.riders where user_id = %s", (user.id,)
        )
        row = await cur.fetchone()
        if row:
            rider_id, on_duty = row["id"], row["on_duty"]
    return Me(
        role=user.role if user else None,
        user_id=user.id if user else None,
        name=user.name if user else None,
        status=user.status if user else None,
        household_id=household_id,
        rider_id=rider_id,
        on_duty=on_duty,
        home_location_saved=home_location_saved,
        consent_version=settings.consent_version,
        leaderboard_consent_version=settings.leaderboard_consent_version,
        refuse_fee_pesewas=settings.refuse_fee_pesewas,
    )
