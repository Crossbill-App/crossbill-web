"""API routes for recording Analytics Events."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from starlette import status

from src.application.analytics.commands.record_analytics_event_use_case import (
    RecordAnalyticsEventUseCase,
    SentAnalyticsEvent,
)
from src.core import container
from src.domain.analytics.entities.analytics_event import Viewport
from src.domain.common.value_objects import BookId, ChapterId
from src.domain.identity import User
from src.infrastructure.analytics.schemas.analytics_event_schemas import AnalyticsEventRequest
from src.infrastructure.common.dependencies import require_analytics_enabled
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.identity.dependencies import get_current_user

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _sent_event(body: AnalyticsEventRequest, user_agent: str | None) -> SentAnalyticsEvent:
    fields = body.event.model_dump(mode="json")
    name = fields.pop("name")
    book_id = fields.pop("book_id", None)
    chapter_id = fields.pop("chapter_id", None)
    return SentAnalyticsEvent(
        name=name,
        form_factor=body.form_factor,
        viewport=Viewport(width=body.viewport.width, height=body.viewport.height),
        user_agent=user_agent,
        book_id=BookId(book_id) if book_id is not None else None,
        chapter_id=ChapterId(chapter_id) if chapter_id is not None else None,
        payload=fields,
    )


@router.post(
    "/events",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        status.HTTP_403_FORBIDDEN: {
            "description": "Analytics is not enabled, or the User has not granted Analytics Consent"
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "The event names a Book or Chapter that is not the User's"
        },
    },
)
@require_analytics_enabled
async def record_analytics_event(
    body: AnalyticsEventRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: RecordAnalyticsEventUseCase = Depends(
        inject_use_case(container.analytics.record_analytics_event_use_case)
    ),
) -> None:
    """Record an Analytics Event, at the time it is received and with the request's User-Agent.

    \f
    Raises:
        HTTPException: 403 if analytics is not enabled on this server
        AnalyticsConsentNotGrantedError: If the User has not granted Analytics Consent (answers 403)
        BookNotFoundError: If the User has no such Book (answers 404)
        ChapterNotFoundError: If the User has no such Chapter in the event's Book (answers 404)
    """
    await use_case.record(current_user.id, _sent_event(body, request.headers.get("user-agent")))
