from dependency_injector import containers, providers

from src.application.learning.commands.discussion.start_discussion_session_use_case import (
    StartDiscussionSessionUseCase,
)
from src.application.learning.commands.flashcards.create_flashcard_for_book_use_case import (
    CreateFlashcardForBookUseCase,
)
from src.application.learning.commands.flashcards.create_flashcard_for_highlight_use_case import (
    CreateFlashcardForHighlightUseCase,
)
from src.application.learning.commands.flashcards.create_flashcard_for_note_use_case import (
    CreateFlashcardForNoteUseCase,
)
from src.application.learning.commands.flashcards.delete_flashcard_use_case import (
    DeleteFlashcardUseCase,
)
from src.application.learning.commands.flashcards.record_ereader_flashcard_reviews_use_case import (
    RecordEreaderFlashcardReviewsUseCase,
)
from src.application.learning.commands.flashcards.record_flashcard_review_use_case import (
    RecordFlashcardReviewUseCase,
)
from src.application.learning.commands.flashcards.set_flashcard_status_use_case import (
    SetFlashcardStatusUseCase,
)
from src.application.learning.commands.flashcards.update_flashcard_use_case import (
    UpdateFlashcardUseCase,
)
from src.application.learning.commands.question_discussion.start_question_discussion_use_case import (
    StartQuestionDiscussionUseCase,
)
from src.application.learning.commands.quiz.start_quiz_session_use_case import (
    StartQuizSessionUseCase,
)
from src.application.learning.commands.send_ai_chat_session_message_use_case import (
    SendAIChatSessionMessageUseCase,
)
from src.application.learning.queries.get_books_with_due_flashcards_use_case import (
    GetBooksWithDueFlashcardsUseCase,
)
from src.application.learning.queries.get_chapter_flashcard_suggestions_use_case import (
    GetChapterFlashcardSuggestionsUseCase,
)
from src.application.learning.queries.get_due_flashcards_use_case import (
    GetDueFlashcardsUseCase,
)
from src.application.learning.queries.get_ereader_book_flashcards_use_case import (
    GetEreaderBookFlashcardsUseCase,
)
from src.application.learning.queries.get_flashcard_suggestions_use_case import (
    GetFlashcardSuggestionsUseCase,
)
from src.application.learning.queries.get_flashcards_by_book_use_case import (
    GetFlashcardsByBookUseCase,
)
from src.application.learning.queries.get_note_flashcard_suggestions_use_case import (
    GetNoteFlashcardSuggestionsUseCase,
)
from src.application.learning.services.chapter_generation_input import (
    ChapterGenerationInputBuilder,
)


class LearningContainer(containers.DeclarativeContainer):
    """Learning module use cases and read models."""

    # Dependencies from shared
    flashcard_repository = providers.Dependency()
    highlight_store = providers.Dependency()
    book_repository = providers.Dependency()
    chapter_repository = providers.Dependency()
    ai_service = providers.Dependency()
    ai_chat_session_repository = providers.Dependency()
    chapter_digest_repository = providers.Dependency()
    note_repository = providers.Dependency()
    review_scheduler = providers.Dependency()

    # Read models: the query adapter (a port implementation) plus the read use
    # cases that routers call, mirroring how commands are exposed.
    book_flashcard_query = providers.Dependency()
    due_flashcard_query = providers.Dependency()
    chapter_generation_context = providers.Dependency()
    chapter_content_reader = providers.Dependency()

    # Flashcards
    create_flashcard_for_highlight_use_case = providers.Factory(
        CreateFlashcardForHighlightUseCase,
        flashcard_repository=flashcard_repository,
        highlight_store=highlight_store,
    )
    create_flashcard_for_book_use_case = providers.Factory(
        CreateFlashcardForBookUseCase,
        flashcard_repository=flashcard_repository,
        book_repository=book_repository,
        chapter_repository=chapter_repository,
    )
    create_flashcard_for_note_use_case = providers.Factory(
        CreateFlashcardForNoteUseCase,
        flashcard_repository=flashcard_repository,
        note_repository=note_repository,
    )
    get_flashcards_by_book_use_case = providers.Factory(
        GetFlashcardsByBookUseCase,
        book_flashcard_query=book_flashcard_query,
        book_repository=book_repository,
    )
    get_books_with_due_flashcards_use_case = providers.Factory(
        GetBooksWithDueFlashcardsUseCase,
        due_flashcard_query=due_flashcard_query,
    )
    get_due_flashcards_use_case = providers.Factory(
        GetDueFlashcardsUseCase,
        due_flashcard_query=due_flashcard_query,
        book_repository=book_repository,
        review_scheduler=review_scheduler,
    )
    update_flashcard_use_case = providers.Factory(
        UpdateFlashcardUseCase,
        flashcard_repository=flashcard_repository,
    )
    delete_flashcard_use_case = providers.Factory(
        DeleteFlashcardUseCase,
        flashcard_repository=flashcard_repository,
    )
    record_flashcard_review_use_case = providers.Factory(
        RecordFlashcardReviewUseCase,
        flashcard_repository=flashcard_repository,
        review_scheduler=review_scheduler,
    )
    get_ereader_book_flashcards_use_case = providers.Factory(
        GetEreaderBookFlashcardsUseCase,
        due_flashcard_query=due_flashcard_query,
        book_repository=book_repository,
        review_scheduler=review_scheduler,
    )
    set_flashcard_status_use_case = providers.Factory(
        SetFlashcardStatusUseCase,
        flashcard_repository=flashcard_repository,
    )
    record_ereader_flashcard_reviews_use_case = providers.Factory(
        RecordEreaderFlashcardReviewsUseCase,
        record_review_use_case=record_flashcard_review_use_case,
        set_status_use_case=set_flashcard_status_use_case,
    )

    # Flashcard suggestions
    get_flashcard_suggestions_use_case = providers.Factory(
        GetFlashcardSuggestionsUseCase,
        highlight_store=highlight_store,
        ai_flashcard_service=ai_service,
    )
    chapter_generation_input_builder = providers.Factory(
        ChapterGenerationInputBuilder,
        chapter_content_reader=chapter_content_reader,
        generation_context=chapter_generation_context,
    )
    get_chapter_flashcard_suggestions_use_case = providers.Factory(
        GetChapterFlashcardSuggestionsUseCase,
        generation_input_builder=chapter_generation_input_builder,
        ai_flashcard_service=ai_service,
    )
    get_note_flashcard_suggestions_use_case = providers.Factory(
        GetNoteFlashcardSuggestionsUseCase,
        note_repository=note_repository,
        highlight_store=highlight_store,
        ai_flashcard_service=ai_service,
    )

    # Quiz
    start_quiz_session_use_case = providers.Factory(
        StartQuizSessionUseCase,
        ai_chat_session_repository=ai_chat_session_repository,
        chapter_content_reader=chapter_content_reader,
        ai_quiz_service=ai_service,
    )

    # Discussion
    start_discussion_session_use_case = providers.Factory(
        StartDiscussionSessionUseCase,
        ai_chat_session_repository=ai_chat_session_repository,
        chapter_content_reader=chapter_content_reader,
        ai_discussion_service=ai_service,
    )

    # Question discussion
    start_question_discussion_use_case = providers.Factory(
        StartQuestionDiscussionUseCase,
        ai_chat_session_repository=ai_chat_session_repository,
        chapter_digest_repository=chapter_digest_repository,
        chapter_content_reader=chapter_content_reader,
        ai_question_discussion_service=ai_service,
    )

    # Every kind of AI Chat Session
    send_ai_chat_session_message_use_case = providers.Factory(
        SendAIChatSessionMessageUseCase,
        ai_chat_session_repository=ai_chat_session_repository,
        ai_chat_session_service=ai_service,
    )
