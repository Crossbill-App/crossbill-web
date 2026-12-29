import type {
  BooksWithDueFlashcards,
  DueFlashcard,
  Flashcard,
  FlashcardReviewRequest,
  FlashcardReviewRequestRating,
  FlashcardStatusRequest,
  FlashcardUpdateRequest,
  FlashcardUpdateResponse,
  PaginatedResponseDueFlashcard,
} from '@/api/generated/model';
import { countBy, omit, orderBy, uniqBy } from 'lodash';
import { http, HttpResponse } from 'msw';
import { coversApi } from './covers';

interface RecordedReview {
  flashcardId: number;
  rating: FlashcardReviewRequestRating;
}

interface DueListRequest {
  bookId: number | null;
  limit: number;
}

export const nothingDue = [
  http.get('/api/v1/flashcards/due', () =>
    HttpResponse.json({
      items: [],
      total: 0,
      offset: 0,
      limit: 50,
    } satisfies PaginatedResponseDueFlashcard)
  ),
  http.get('/api/v1/flashcards/due/books', () =>
    HttpResponse.json({ total: 0, books: [] } satisfies BooksWithDueFlashcards)
  ),
];

/** The books `due` come from, the one with most first. */
const booksOf = (due: DueFlashcard[]): BooksWithDueFlashcards => {
  const counts = countBy(due, 'book_id');
  return {
    total: due.length,
    books: orderBy(uniqBy(due, 'book_id'), ({ book_id }) => counts[book_id], 'desc').map(
      ({ book_id, book_title }) => ({
        id: book_id,
        title: book_title,
        cover_file: `${book_id}.jpg`,
        cover_blurhash: null,
      })
    ),
  };
};

const asFlashcard = (flashcard: DueFlashcard): Flashcard =>
  omit(flashcard, ['book_title', 'chapter_name', 'highlight_text', 'note_title', 'previews']);

/**
 * The due list and the calls a review makes on it. A reviewed, suspended or
 * deleted flashcard leaves the list the next GET serves, as on the server.
 */
export const reviewApi = ({ flashcards }: { flashcards: DueFlashcard[] }) => {
  const state = {
    flashcards: [...flashcards],
    reviews: [] as RecordedReview[],
    dueListRequests: [] as DueListRequest[],
  };

  const isDue = (flashcard: DueFlashcard) =>
    flashcard.status === 'active' &&
    !state.reviews.some((review) => review.flashcardId === flashcard.id);

  const findFlashcard = (flashcardId: string | readonly string[] | undefined) =>
    state.flashcards.find((flashcard) => flashcard.id === Number(flashcardId));

  const replaceFlashcard = (updated: DueFlashcard) => {
    state.flashcards = state.flashcards.map((flashcard) =>
      flashcard.id === updated.id ? updated : flashcard
    );
  };

  const handlers = [
    ...coversApi(),
    http.get('/api/v1/flashcards/due', ({ request }) => {
      const params = new URL(request.url).searchParams;
      const bookId = params.has('book_id') ? Number(params.get('book_id')) : null;
      const limit = Number(params.get('limit') ?? 50);
      const offset = Number(params.get('offset') ?? 0);
      state.dueListRequests.push({ bookId, limit });

      const due = state.flashcards.filter(
        (flashcard) => isDue(flashcard) && (bookId === null || flashcard.book_id === bookId)
      );
      return HttpResponse.json({
        items: due.slice(offset, offset + limit),
        total: due.length,
        offset,
        limit,
      } satisfies PaginatedResponseDueFlashcard);
    }),

    http.get('/api/v1/flashcards/due/books', () =>
      HttpResponse.json(booksOf(state.flashcards.filter(isDue)))
    ),

    http.post('/api/v1/flashcards/:flashcardId/reviews', async ({ params, request }) => {
      const flashcard = findFlashcard(params.flashcardId);
      if (!flashcard) return new HttpResponse(null, { status: 404 });

      const body = (await request.json()) as FlashcardReviewRequest;
      state.reviews.push({ flashcardId: flashcard.id, rating: body.rating });
      return HttpResponse.json(asFlashcard(flashcard));
    }),

    http.put('/api/v1/flashcards/:flashcardId/status', async ({ params, request }) => {
      const flashcard = findFlashcard(params.flashcardId);
      if (!flashcard) return new HttpResponse(null, { status: 404 });

      const body = (await request.json()) as FlashcardStatusRequest;
      const updated = { ...flashcard, status: body.status };
      replaceFlashcard(updated);
      return HttpResponse.json(asFlashcard(updated));
    }),

    http.put('/api/v1/flashcards/:flashcardId', async ({ params, request }) => {
      const flashcard = findFlashcard(params.flashcardId);
      if (!flashcard) return new HttpResponse(null, { status: 404 });

      const body = (await request.json()) as FlashcardUpdateRequest;
      const updated = {
        ...flashcard,
        question: body.question ?? flashcard.question,
        answer: body.answer ?? flashcard.answer,
      };
      replaceFlashcard(updated);
      return HttpResponse.json({
        success: true,
        message: 'Flashcard updated',
        flashcard: asFlashcard(updated),
      } satisfies FlashcardUpdateResponse);
    }),

    http.delete('/api/v1/flashcards/:flashcardId', ({ params }) => {
      state.flashcards = state.flashcards.filter(
        (flashcard) => flashcard.id !== Number(params.flashcardId)
      );
      return HttpResponse.json({ success: true, message: 'Flashcard deleted' });
    }),
  ];

  return { handlers, state };
};

/** Answers Flashcard Reviews with `status`: every one, or with `once` the next. */
export const failingFlashcardReviews = (status: number, { once = false } = {}) =>
  http.post('/api/v1/flashcards/:flashcardId/reviews', () => HttpResponse.json(null, { status }), {
    once,
  });
