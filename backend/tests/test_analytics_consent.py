"""The analytics switch and each User's Analytics Consent."""

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.models import AnalyticsConsent, User

CONSENT_URL = "/api/v1/analytics/consent"


@pytest.fixture
def analytics_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ANALYTICS_ENABLED", True)


async def consent_rows(db_session: AsyncSession, user_id: int) -> int:
    return (
        await db_session.scalar(
            select(func.count())
            .select_from(AnalyticsConsent)
            .where(AnalyticsConsent.user_id == user_id)
        )
        or 0
    )


async def test_the_analytics_flag_is_off_by_default(client: AsyncClient) -> None:
    response = await client.get("/api/v1/settings")

    assert response.json()["feature_flags"]["analytics"] is False


@pytest.mark.usefixtures("analytics_enabled")
async def test_the_analytics_flag_is_on_when_analytics_is_enabled(client: AsyncClient) -> None:
    response = await client.get("/api/v1/settings")

    assert response.json()["feature_flags"]["analytics"] is True


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
async def test_the_consent_endpoints_answer_403_while_analytics_is_off(
    client: AsyncClient, db_session: AsyncSession, test_user: User, method: str
) -> None:
    response = await client.request(method, CONSENT_URL)

    assert response.status_code == 403
    assert await consent_rows(db_session, test_user.id) == 0


@pytest.mark.usefixtures("analytics_enabled")
async def test_a_user_who_never_granted_consent_has_none(client: AsyncClient) -> None:
    response = await client.get(CONSENT_URL)

    assert response.status_code == 200
    assert response.json() == {"granted_at": None}


@pytest.mark.usefixtures("analytics_enabled")
async def test_granting_consent_stores_it_with_the_time_it_was_granted(
    client: AsyncClient,
) -> None:
    before = datetime.now(UTC)
    granted = await client.put(CONSENT_URL)
    after = datetime.now(UTC)

    assert granted.status_code == 200
    granted_at = datetime.fromisoformat(granted.json()["granted_at"])
    assert before <= granted_at <= after
    assert (await client.get(CONSENT_URL)).json() == granted.json()


@pytest.mark.usefixtures("analytics_enabled")
async def test_granting_consent_again_keeps_the_time_it_was_first_granted(
    client: AsyncClient,
) -> None:
    first = await client.put(CONSENT_URL)
    second = await client.put(CONSENT_URL)

    assert second.status_code == 200
    assert second.json() == first.json()


@pytest.mark.usefixtures("analytics_enabled")
async def test_withdrawing_consent_removes_it(
    client: AsyncClient, db_session: AsyncSession, test_user: User
) -> None:
    await client.put(CONSENT_URL)

    response = await client.delete(CONSENT_URL)

    assert response.status_code == 204
    assert (await client.get(CONSENT_URL)).json() == {"granted_at": None}
    assert await consent_rows(db_session, test_user.id) == 0


@pytest.mark.usefixtures("analytics_enabled")
async def test_withdrawing_consent_that_was_never_granted_succeeds(client: AsyncClient) -> None:
    response = await client.delete(CONSENT_URL)

    assert response.status_code == 204
    assert (await client.get(CONSENT_URL)).json() == {"granted_at": None}


@pytest.mark.usefixtures("analytics_enabled")
async def test_one_users_consent_does_not_affect_another_users(
    client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    db_session.add(AnalyticsConsent(user_id=other_user.id, granted_at=datetime.now(UTC)))
    await db_session.commit()

    assert (await client.get(CONSENT_URL)).json() == {"granted_at": None}

    await client.put(CONSENT_URL)
    await client.delete(CONSENT_URL)

    assert await consent_rows(db_session, other_user.id) == 1


async def test_deleting_a_user_deletes_their_consent(
    db_session: AsyncSession, other_user: User
) -> None:
    db_session.add(AnalyticsConsent(user_id=other_user.id, granted_at=datetime.now(UTC)))
    await db_session.commit()

    await db_session.execute(delete(User).where(User.id == other_user.id))
    await db_session.commit()

    assert await consent_rows(db_session, other_user.id) == 0
