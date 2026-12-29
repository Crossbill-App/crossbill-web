import { getGetBookDetailsQueryKey, useUpdateBook } from '@/api/generated/books/books.ts';
import type { BookDetails } from '@/api/generated/model';
import { RATING_STEP } from '@/components/bookRating/BookRating.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { COARSE_POINTER_QUERY } from '@/theme/theme.ts';
import { Rating } from '@mui/material';
import { useQueryClient } from '@tanstack/react-query';
import { useRef } from 'react';
import { useTranslation } from 'react-i18next';

interface BookRatingInputProps {
  book: BookDetails;
}

/** Sets, changes and clears the Book Rating, saving each change at once. */
export const BookRatingInput = ({ book }: BookRatingInputProps) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();

  const starsRef = useRef<HTMLElement>(null);

  const { mutate, isPending, variables } = useUpdateBook({
    mutation: {
      // Every arrow key press saves, so saves run one at a time and the last one wins.
      scope: { id: `book-rating-${book.id}` },
      onSuccess: (_, { data }) => {
        queryClient.setQueryData<BookDetails>(
          getGetBookDetailsQueryKey(book.id),
          (current) => current && { ...current, rating: data.rating }
        );
        cache.bookChanged(book.id);
      },
      onError: mutationErrorHandler(t('book.rating.saveError')),
    },
  });

  const rating = (isPending ? variables.data.rating : book.rating) ?? null;

  /** MUI draws the focused value over the real one, so focus has to follow a rollback. */
  const focusSavedRating = () => {
    const stars = starsRef.current;
    if (!stars?.contains(document.activeElement)) return;
    const saved = queryClient.getQueryData<BookDetails>(getGetBookDetailsQueryKey(book.id));
    stars.querySelector<HTMLInputElement>(`input[value="${saved?.rating ?? ''}"]`)?.focus();
  };

  return (
    // Clicking the current value clears it; the arrow keys reach "Not rated" instead.
    <Rating
      ref={starsRef}
      role="radiogroup"
      aria-label={t('book.rating.label')}
      value={rating}
      precision={RATING_STEP}
      onChange={(_, value) =>
        mutate({ bookId: book.id, data: { rating: value } }, { onError: focusSavedRating })
      }
      getLabelText={(count) => t('components.bookRating.stars', { count })}
      emptyLabelText={t('book.rating.notRated')}
      // Larger for touch, where half a star is a tap target of its own.
      sx={{ fontSize: 28, [COARSE_POINTER_QUERY]: { fontSize: 32 } }}
    />
  );
};
