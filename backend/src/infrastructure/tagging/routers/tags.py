"""API routes for tags, tag groups and tag-highlight associations."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.application.reading.commands.tag_associations.add_tag_to_highlight_by_id_use_case import (
    AddTagToHighlightByIdUseCase,
)
from src.application.reading.commands.tag_associations.add_tag_to_highlight_by_name_use_case import (
    AddTagToHighlightByNameUseCase,
)
from src.application.reading.commands.tag_associations.remove_tag_from_highlight_use_case import (
    RemoveTagFromHighlightUseCase,
)
from src.application.tagging.commands.tag_groups.create_tag_group_use_case import (
    CreateTagGroupUseCase,
)
from src.application.tagging.commands.tag_groups.delete_tag_group_use_case import (
    DeleteTagGroupUseCase,
)
from src.application.tagging.commands.tag_groups.update_tag_group_association_use_case import (
    UpdateTagGroupAssociationUseCase,
)
from src.application.tagging.commands.tag_groups.update_tag_group_use_case import (
    UpdateTagGroupUseCase,
)
from src.application.tagging.commands.tags.create_tag_use_case import (
    CreateTagUseCase,
)
from src.application.tagging.commands.tags.delete_tag_use_case import (
    DeleteTagUseCase,
)
from src.application.tagging.commands.tags.update_tag_name_use_case import (
    UpdateTagNameUseCase,
)
from src.application.tagging.queries.get_tags_for_book_use_case import (
    GetTagsForBookUseCase,
)
from src.core import container
from src.database import DatabaseSession
from src.domain.common.exceptions import ValidationError
from src.domain.common.value_objects import TagId, UserId
from src.domain.identity.entities.user import User
from src.domain.learning.entities.flashcard import Flashcard
from src.domain.reading.entities.highlight import Highlight as DomainHighlight
from src.domain.reading.services.highlight_style_resolver import ResolvedLabel
from src.domain.tagging.entities.tag import Tag as DomainTag
from src.domain.tagging.exceptions import TagGroupNotFoundError, TagNotFoundError
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.schemas import CollectionResponse
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.learning.schemas.flashcard_builders import build_flashcard_schema
from src.infrastructure.reading.schemas import (
    Highlight,
    HighlightLabel,
)
from src.infrastructure.tagging.repositories import TagRepository
from src.infrastructure.tagging.schemas import (
    Tag,
    TagAssociationRequest,
    TagCreateRequest,
    TagGroup,
    TagGroupCreateRequest,
    TagInBook,
    TagUpdateRequest,
)

router = APIRouter(prefix="", tags=["tags"])


def _highlight_schema(
    highlight: DomainHighlight,
    flashcards: list[Flashcard],
    tags: list[DomainTag],
    labels: dict[int, ResolvedLabel],
) -> Highlight:
    resolved = (
        labels.get(highlight.highlight_style_id.value) if highlight.highlight_style_id else None
    )

    return Highlight(
        id=highlight.id.value,
        book_id=highlight.book_id.value,
        chapter_id=highlight.chapter_id.value if highlight.chapter_id else None,
        text=highlight.text,
        chapter=None,
        chapter_number=None,
        datetime=highlight.datetime,
        label=HighlightLabel(
            highlight_style_id=highlight.highlight_style_id.value
            if highlight.highlight_style_id
            else None,
            text=resolved.label if resolved else None,
            ui_color=resolved.ui_color if resolved else None,
        )
        if highlight.highlight_style_id
        else None,
        removed_from_devices=highlight.is_removed_from_devices(),
        tags=[
            TagInBook(
                id=tag.id.value,
                name=tag.name,
                tag_group_id=tag.tag_group_id,
            )
            for tag in tags
        ],
        flashcards=[build_flashcard_schema(fc) for fc in flashcards],
        created_at=highlight.created_at,
        updated_at=highlight.updated_at,
    )


@router.post(
    "/tag-groups",
    response_model=TagGroup,
    status_code=status.HTTP_200_OK,
)
async def create_or_update_tag_group(
    request: TagGroupCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    create_use_case: CreateTagGroupUseCase = Depends(
        inject_use_case(container.tagging.create_tag_group_use_case)
    ),
    update_use_case: UpdateTagGroupUseCase = Depends(
        inject_use_case(container.tagging.update_tag_group_use_case)
    ),
) -> TagGroup:
    """
    Create a new tag group or update an existing one.

    A request that carries an ``id`` renames that tag group; one without creates
    a tag group in the book.

    \f
    Args:
        request: Tag group creation/update request
        create_use_case: CreateTagGroupUseCase injected via dependency container
        update_use_case: UpdateTagGroupUseCase injected via dependency container

    Returns:
        Created or updated TagGroup

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
        TagGroupNotFoundError: If the book holds no tag group with the given id
            (answers 404)
        DuplicateTagGroupNameError: If the book already has a tag group with
            that name (answers 409)
    """
    # Create or update based on whether ID is provided
    if request.id is not None:
        # Update existing
        tag_group = await update_use_case.update_group(
            group_id=request.id,
            book_id=request.book_id,
            new_name=request.name,
            user_id=current_user.id.value,
        )
    else:
        # Create new
        tag_group = await create_use_case.create_group(
            book_id=request.book_id,
            name=request.name,
            user_id=current_user.id.value,
        )

    # Manually construct response to handle value objects
    return TagGroup(
        id=tag_group.id.value,
        book_id=tag_group.book_id.value,
        name=tag_group.name,
    )


@router.delete(
    "/tag-groups/{tag_group_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_tag_group(
    tag_group_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: DeleteTagGroupUseCase = Depends(
        inject_use_case(container.tagging.delete_tag_group_use_case)
    ),
) -> None:
    """
    Delete a tag group.

    \f
    Args:
        tag_group_id: ID of the tag group to delete
        use_case: DeleteTagGroupUseCase injected via dependency container

    Raises:
        TagGroupNotFoundError: If the user has no such tag group (answers 404)
    """
    success = await use_case.delete_group(tag_group_id, current_user.id.value)
    if not success:
        raise TagGroupNotFoundError(tag_group_id)


@router.get(
    "/books/{book_id}/tags",
    response_model=CollectionResponse[Tag],
    status_code=status.HTTP_200_OK,
)
async def get_tags(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetTagsForBookUseCase = Depends(
        inject_use_case(container.tagging.get_tags_for_book_use_case)
    ),
) -> CollectionResponse[Tag]:
    """
    Get all tags for a book.

    \f
    Args:
        book_id: ID of the book
        use_case: GetTagsForBookUseCase injected via dependency container

    Returns:
        List of Tags for the book

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    tags = await use_case.get_tags(book_id, current_user.id.value)
    return CollectionResponse[Tag](
        items=[
            Tag(
                id=tag.id.value,
                book_id=tag.book_id.value,
                name=tag.name,
                tag_group_id=tag.tag_group_id,
            )
            for tag in tags
        ]
    )


@router.post(
    "/books/{book_id}/tag",
    response_model=Tag,
    status_code=status.HTTP_201_CREATED,
)
async def create_tag(
    book_id: int,
    request: TagCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: CreateTagUseCase = Depends(inject_use_case(container.tagging.create_tag_use_case)),
) -> Tag:
    """
    Create a new tag for a book.

    A tag of that name the book already has is returned instead, unchanged and
    still with 201.

    \f
    Args:
        book_id: ID of the book
        request: Request containing tag name
        use_case: CreateTagUseCase injected via dependency container

    Returns:
        Created Tag, or the book's existing tag of that name

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    tag = await use_case.create_tag(book_id, request.name, user_id=current_user.id.value)
    return Tag(
        id=tag.id.value,
        book_id=tag.book_id.value,
        name=tag.name,
        tag_group_id=tag.tag_group_id,
    )


@router.delete(
    "/books/{book_id}/tag/{tag_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_tag(
    book_id: int,
    tag_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: DeleteTagUseCase = Depends(inject_use_case(container.tagging.delete_tag_use_case)),
) -> None:
    """
    Delete a tag from a book.

    This will also remove the tag from all highlights it was associated with.

    \f
    Args:
        book_id: ID of the book
        tag_id: ID of the tag to delete
        use_case: DeleteTagUseCase injected via dependency container

    Raises:
        TagNotFoundError: If the user has no such tag, or it belongs to another
            book (answers 404)
    """
    deleted = await use_case.delete_tag(book_id, tag_id, current_user.id.value)
    if not deleted:
        raise TagNotFoundError(tag_id)


@router.post(
    "/books/{book_id}/tag/{tag_id}",
    response_model=Tag,
    status_code=status.HTTP_200_OK,
)
async def update_tag(
    book_id: int,
    tag_id: int,
    request: TagUpdateRequest,
    db: DatabaseSession,
    current_user: Annotated[User, Depends(get_current_user)],
    tag_use_case: UpdateTagNameUseCase = Depends(
        inject_use_case(container.tagging.update_tag_name_use_case)
    ),
    group_use_case: UpdateTagGroupAssociationUseCase = Depends(
        inject_use_case(container.tagging.update_tag_group_association_use_case)
    ),
) -> Tag:
    """
    Update a tag's name and/or tag group association.

    ``name`` is applied when present. ``tag_group_id`` is always applied, so a
    request that leaves it out or sends null takes the tag out of its group.

    \f
    Args:
        book_id: ID of the book
        tag_id: ID of the tag to update
        request: Request containing updated tag information
        tag_use_case: UpdateTagNameUseCase injected via dependency container
        group_use_case: UpdateTagGroupAssociationUseCase injected via dependency
            container

    Returns:
        Updated Tag

    Raises:
        TagNotFoundError: If the user has no such tag, or it belongs to another
            book (answers 404)
        DuplicateTagNameError: If the book already has a tag with the new name
            (answers 409)
        TagGroupNotFoundError: If the book holds no tag group with the given id
            (answers 404)
    """
    # Update name if provided
    if request.name is not None:
        tag = await tag_use_case.update_tag_name(
            book_id=book_id,
            tag_id=tag_id,
            new_name=request.name,
            user_id=current_user.id.value,
        )
    else:
        # TODO: Fix this direct repository call. It is apparently done just so that tag is not
        # undefined before we return from this route.
        # Load tag for group update
        tag_repo = TagRepository(db)
        tag = await tag_repo.find_by_id(TagId(tag_id), UserId(current_user.id.value))
        if not tag:
            raise TagNotFoundError(tag_id)

    # Update group association if provided (including None to clear)
    if hasattr(request, "tag_group_id"):
        tag = await group_use_case.update_association(
            book_id=book_id,
            tag_id=tag_id,
            group_id=request.tag_group_id,
            user_id=current_user.id.value,
        )

    return Tag(
        id=tag.id.value,
        book_id=tag.book_id.value,
        name=tag.name,
        tag_group_id=tag.tag_group_id,
    )


@router.post(
    "/books/{book_id}/highlight/{highlight_id}/tag",
    response_model=Highlight,
    status_code=status.HTTP_200_OK,
)
async def add_tag_to_highlight(
    book_id: int,
    highlight_id: int,
    request: TagAssociationRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    add_by_id_use_case: AddTagToHighlightByIdUseCase = Depends(
        inject_use_case(container.reading.add_tag_to_highlight_by_id_use_case)
    ),
    add_by_name_use_case: AddTagToHighlightByNameUseCase = Depends(
        inject_use_case(container.reading.add_tag_to_highlight_by_name_use_case)
    ),
) -> Highlight:
    """
    Add a tag to a highlight.

    If a tag name is provided and doesn't exist, it will be created first.
    If a tag_id is provided, it will be used directly.

    \f
    Args:
        book_id: ID of the book
        highlight_id: ID of the highlight
        request: Request containing either tag name or tag_id
        add_by_id_use_case: AddTagToHighlightByIdUseCase injected via dependency
            container
        add_by_name_use_case: AddTagToHighlightByNameUseCase injected via
            dependency container

    Returns:
        Updated Highlight with tags

    Raises:
        ValidationError: If the request has neither tag_id nor name (answers 400)
        HighlightNotFoundError: If the user has no such highlight, or, for a tag
            name, it is in another book (answers 404)
        TagNotFoundError: If the user has no tag with that tag_id (answers 404)
        TagFromAnotherBookError: If the tag belongs to another book than the
            highlight (answers 400)
    """
    # Add tag by ID or by name (with get_or_create)
    if request.tag_id is not None:
        highlight, flashcards, tags, labels = await add_by_id_use_case.add_tag(
            highlight_id, request.tag_id, current_user.id.value
        )
    elif request.name is not None:
        highlight, flashcards, tags, labels = await add_by_name_use_case.add_tag(
            book_id, highlight_id, request.name, current_user.id.value
        )
    else:
        raise ValidationError("Either tag_id or name must be provided")

    return _highlight_schema(highlight, flashcards, tags, labels)


@router.delete(
    "/books/{book_id}/highlight/{highlight_id}/tag/{tag_id}",
    response_model=Highlight,
    status_code=status.HTTP_200_OK,
)
async def remove_tag_from_highlight(
    book_id: int,
    highlight_id: int,
    tag_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: RemoveTagFromHighlightUseCase = Depends(
        inject_use_case(container.reading.remove_tag_from_highlight_use_case)
    ),
) -> Highlight:
    """
    Remove a tag from a highlight.

    \f
    Args:
        book_id: ID of the book
        highlight_id: ID of the highlight
        tag_id: ID of the tag to remove
        use_case: RemoveTagFromHighlightUseCase injected via dependency container

    Returns:
        Updated Highlight with tags

    Raises:
        HighlightNotFoundError: If the user has no such highlight (answers 404)
    """
    highlight, flashcards, tags, labels = await use_case.remove_tag(
        highlight_id, tag_id, current_user.id.value
    )

    return _highlight_schema(highlight, flashcards, tags, labels)
