from dependency_injector import containers, providers

from src.application.tagging.commands.tag_groups.create_tag_group_use_case import (
    CreateTagGroupUseCase,
)
from src.application.tagging.commands.tag_groups.delete_tag_group_use_case import (
    DeleteTagGroupUseCase,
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
from src.application.tagging.commands.tags.update_tag_use_case import (
    UpdateTagUseCase,
)
from src.application.tagging.queries.get_tags_for_book_use_case import (
    GetTagsForBookUseCase,
)


class TaggingContainer(containers.DeclarativeContainer):
    """Tagging module use cases."""

    # Dependencies from shared
    tag_store = providers.Dependency()
    book_repository = providers.Dependency()
    transaction = providers.Dependency()

    # Tags
    create_tag_use_case = providers.Factory(
        CreateTagUseCase,
        tag_store=tag_store,
        book_repository=book_repository,
        transaction=transaction,
    )
    delete_tag_use_case = providers.Factory(
        DeleteTagUseCase,
        tag_store=tag_store,
        transaction=transaction,
    )
    update_tag_use_case = providers.Factory(
        UpdateTagUseCase,
        tag_store=tag_store,
        transaction=transaction,
    )
    get_tags_for_book_use_case = providers.Factory(
        GetTagsForBookUseCase,
        tag_store=tag_store,
        book_repository=book_repository,
    )

    # Tag groups
    create_tag_group_use_case = providers.Factory(
        CreateTagGroupUseCase,
        tag_store=tag_store,
        book_repository=book_repository,
        transaction=transaction,
    )
    update_tag_group_use_case = providers.Factory(
        UpdateTagGroupUseCase,
        tag_store=tag_store,
        book_repository=book_repository,
        transaction=transaction,
    )
    delete_tag_group_use_case = providers.Factory(
        DeleteTagGroupUseCase,
        tag_store=tag_store,
        transaction=transaction,
    )
