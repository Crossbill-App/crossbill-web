from dependency_injector import containers, providers

from src.application.analytics.commands.grant_analytics_consent_use_case import (
    GrantAnalyticsConsentUseCase,
)
from src.application.analytics.commands.record_analytics_event_use_case import (
    RecordAnalyticsEventUseCase,
)
from src.application.analytics.commands.withdraw_analytics_consent_use_case import (
    WithdrawAnalyticsConsentUseCase,
)
from src.application.analytics.queries.get_analytics_consent_use_case import (
    GetAnalyticsConsentUseCase,
)
from src.application.analytics.services.analytics_event_recorder import AnalyticsEventRecorder


class AnalyticsContainer(containers.DeclarativeContainer):
    """Analytics module use cases."""

    analytics_consent_repository = providers.Dependency()
    analytics_event_repository = providers.Dependency()
    book_repository = providers.Dependency()
    chapter_repository = providers.Dependency()

    analytics_event_recorder = providers.Factory(
        AnalyticsEventRecorder,
        analytics_consent_repository=analytics_consent_repository,
        analytics_event_repository=analytics_event_repository,
        book_repository=book_repository,
        chapter_repository=chapter_repository,
    )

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
    record_analytics_event_use_case = providers.Factory(
        RecordAnalyticsEventUseCase,
        analytics_event_recorder=analytics_event_recorder,
    )
