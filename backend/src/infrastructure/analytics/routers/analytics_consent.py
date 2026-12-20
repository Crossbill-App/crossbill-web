"""API routes for the User's Analytics Consent."""

from typing import Annotated

from fastapi import APIRouter, Depends
from starlette import status

from src.application.analytics.commands.grant_analytics_consent_use_case import (
    GrantAnalyticsConsentUseCase,
)
from src.application.analytics.commands.withdraw_analytics_consent_use_case import (
    WithdrawAnalyticsConsentUseCase,
)
from src.application.analytics.queries.get_analytics_consent_use_case import (
    GetAnalyticsConsentUseCase,
)
from src.core import container
from src.domain.analytics.entities.analytics_consent import AnalyticsConsent
from src.domain.identity import User
from src.infrastructure.analytics.schemas.analytics_consent_schemas import (
    AnalyticsConsentResponse,
)
from src.infrastructure.common.dependencies import (
    ANALYTICS_DISABLED_RESPONSES,
    require_analytics_enabled,
)
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.identity import get_current_user

router = APIRouter(
    prefix="/analytics",
    tags=["analytics"],
    dependencies=[Depends(require_analytics_enabled)],
    responses=ANALYTICS_DISABLED_RESPONSES,
)


def _consent_to_schema(consent: AnalyticsConsent | None) -> AnalyticsConsentResponse:
    return AnalyticsConsentResponse(granted_at=consent.granted_at if consent else None)


@router.get("/consent", response_model=AnalyticsConsentResponse)
async def get_analytics_consent(
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetAnalyticsConsentUseCase = Depends(
        inject_use_case(container.analytics.get_analytics_consent_use_case)
    ),
) -> AnalyticsConsentResponse:
    """Return the User's Analytics Consent; `granted_at` is null until they grant it."""
    return _consent_to_schema(await use_case.get_consent(current_user.id))


@router.put("/consent", response_model=AnalyticsConsentResponse)
async def grant_analytics_consent(
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GrantAnalyticsConsentUseCase = Depends(
        inject_use_case(container.analytics.grant_analytics_consent_use_case)
    ),
) -> AnalyticsConsentResponse:
    """Grant the User's Analytics Consent. Granting it again keeps the time it was first granted."""
    return _consent_to_schema(await use_case.grant(current_user.id))


@router.delete("/consent", status_code=status.HTTP_204_NO_CONTENT)
async def withdraw_analytics_consent(
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: WithdrawAnalyticsConsentUseCase = Depends(
        inject_use_case(container.analytics.withdraw_analytics_consent_use_case)
    ),
) -> None:
    """Withdraw the User's Analytics Consent."""
    await use_case.withdraw(current_user.id)
