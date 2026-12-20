from dependency_injector import containers, providers

from src.application.analytics.commands.grant_analytics_consent_use_case import (
    GrantAnalyticsConsentUseCase,
)
from src.application.analytics.commands.withdraw_analytics_consent_use_case import (
    WithdrawAnalyticsConsentUseCase,
)
from src.application.analytics.queries.get_analytics_consent_use_case import (
    GetAnalyticsConsentUseCase,
)


class AnalyticsContainer(containers.DeclarativeContainer):
    """Analytics module use cases."""

    analytics_consent_repository = providers.Dependency()

    get_analytics_consent_use_case = providers.Factory(
        GetAnalyticsConsentUseCase,
        analytics_consent_repository=analytics_consent_repository,
    )
    grant_analytics_consent_use_case = providers.Factory(
        GrantAnalyticsConsentUseCase,
        analytics_consent_repository=analytics_consent_repository,
    )
    withdraw_analytics_consent_use_case = providers.Factory(
        WithdrawAnalyticsConsentUseCase,
        analytics_consent_repository=analytics_consent_repository,
    )
