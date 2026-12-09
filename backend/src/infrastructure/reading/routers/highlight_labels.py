"""Router for highlight label management."""

from fastapi import APIRouter, Depends, status

from src.application.reading.commands.highlight_labels.edit_highlight_label_use_case import (
    EditHighlightLabelUseCase,
)
from src.application.reading.queries.get_book_highlight_labels_use_case import (
    GetBookHighlightLabelsUseCase,
)
from src.application.reading.queries.get_global_highlight_labels_use_case import (
    GetGlobalHighlightLabelsUseCase,
)
from src.core import container
from src.domain.identity.entities.user import User
from src.domain.reading.value_objects.highlight_label import LabelableColor
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.schemas import CollectionResponse
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.reading.schemas.highlight_schemas import (
    GlobalHighlightLabel,
    HighlightColorLabel,
    HighlightLabelInBook,
    HighlightLabelSet,
)

router = APIRouter(tags=["highlight-labels"])


@router.get(
    "/books/{book_id}/highlight-labels",
    response_model=CollectionResponse[HighlightLabelInBook],
)
async def get_book_highlight_labels(
    book_id: int,
    current_user: User = Depends(get_current_user),
    use_case: GetBookHighlightLabelsUseCase = Depends(
        inject_use_case(container.reading.get_book_highlight_labels_use_case)
    ),
) -> CollectionResponse[HighlightLabelInBook]:
    """List the colours the book's highlights are drawn in.

    Each colour comes with the number of highlights drawn in it, the book's own
    label for it and the global label it inherits while the book has none.

    \f
    Args:
        book_id: ID of the book
        use_case: GetBookHighlightLabelsUseCase injected via dependency container

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    views = await use_case.execute(book_id=book_id, user_id=current_user.id.value)
    return CollectionResponse[HighlightLabelInBook](
        items=[
            HighlightLabelInBook(
                color=view.color,
                display_color=view.display_color,
                label=view.label,
                global_label=view.global_label,
                highlight_count=view.highlight_count,
            )
            for view in views
        ]
    )


@router.put("/books/{book_id}/highlight-labels/{color}", response_model=HighlightColorLabel)
async def set_book_highlight_label(
    book_id: int,
    color: LabelableColor,
    body: HighlightLabelSet,
    current_user: User = Depends(get_current_user),
    use_case: EditHighlightLabelUseCase = Depends(
        inject_use_case(container.reading.edit_highlight_label_use_case)
    ),
) -> HighlightColorLabel:
    """Name a colour in one book, overriding the global label for it there.

    \f
    Args:
        book_id: ID of the book
        color: The colour to name
        body: The label
        use_case: EditHighlightLabelUseCase injected via dependency container

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    saved = await use_case.set_label(
        user_id=current_user.id.value, color=color, label=body.label, book_id=book_id
    )
    return HighlightColorLabel(color=saved.color, label=saved.label)


@router.delete("/books/{book_id}/highlight-labels/{color}", status_code=status.HTTP_204_NO_CONTENT)
async def clear_book_highlight_label(
    book_id: int,
    color: LabelableColor,
    current_user: User = Depends(get_current_user),
    use_case: EditHighlightLabelUseCase = Depends(
        inject_use_case(container.reading.edit_highlight_label_use_case)
    ),
) -> None:
    """Clear a book's label for a colour, which then falls back to the global label.

    Answers 204 whether or not the book had a label for the colour.

    \f
    Args:
        book_id: ID of the book
        color: The colour to clear
        use_case: EditHighlightLabelUseCase injected via dependency container

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    await use_case.clear_label(user_id=current_user.id.value, color=color, book_id=book_id)


@router.get("/highlight-labels", response_model=CollectionResponse[GlobalHighlightLabel])
async def get_global_highlight_labels(
    current_user: User = Depends(get_current_user),
    use_case: GetGlobalHighlightLabelsUseCase = Depends(
        inject_use_case(container.reading.get_global_highlight_labels_use_case)
    ),
) -> CollectionResponse[GlobalHighlightLabel]:
    """List the labelable colours, each with the global label given to it, if any.

    \f
    Args:
        use_case: GetGlobalHighlightLabelsUseCase injected via dependency container
    """
    views = await use_case.execute(user_id=current_user.id.value)
    return CollectionResponse[GlobalHighlightLabel](
        items=[
            GlobalHighlightLabel(
                color=view.color, display_color=view.display_color, label=view.label
            )
            for view in views
        ]
    )


@router.put("/highlight-labels/{color}", response_model=HighlightColorLabel)
async def set_global_highlight_label(
    color: LabelableColor,
    body: HighlightLabelSet,
    current_user: User = Depends(get_current_user),
    use_case: EditHighlightLabelUseCase = Depends(
        inject_use_case(container.reading.edit_highlight_label_use_case)
    ),
) -> HighlightColorLabel:
    """Name a colour globally: in every book that has no label of its own for it.

    \f
    Args:
        color: The colour to name
        body: The label
        use_case: EditHighlightLabelUseCase injected via dependency container
    """
    saved = await use_case.set_label(user_id=current_user.id.value, color=color, label=body.label)
    return HighlightColorLabel(color=saved.color, label=saved.label)


@router.delete("/highlight-labels/{color}", status_code=status.HTTP_204_NO_CONTENT)
async def clear_global_highlight_label(
    color: LabelableColor,
    current_user: User = Depends(get_current_user),
    use_case: EditHighlightLabelUseCase = Depends(
        inject_use_case(container.reading.edit_highlight_label_use_case)
    ),
) -> None:
    """Clear the global label for a colour; books keep their own labels for it.

    Answers 204 whether or not the colour had a global label.

    \f
    Args:
        color: The colour to clear
        use_case: EditHighlightLabelUseCase injected via dependency container
    """
    await use_case.clear_label(user_id=current_user.id.value, color=color)
