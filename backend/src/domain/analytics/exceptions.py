"""Analytics module domain exceptions."""

from src.domain.common.exceptions import AuthorizationError


class AnalyticsDisabledError(AuthorizationError):
    """Raised when an Analytics Event is recorded while the instance has analytics off."""

    def __init__(self) -> None:
        super().__init__("Analytics is not enabled on this server")


class AnalyticsConsentNotGrantedError(AuthorizationError):
    """Raised when an Analytics Event is recorded for a User without Analytics Consent."""

    def __init__(self) -> None:
        super().__init__("The User has not granted Analytics Consent")
