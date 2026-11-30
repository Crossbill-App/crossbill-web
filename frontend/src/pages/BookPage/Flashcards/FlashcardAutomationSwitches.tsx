import { getGetBookDetailsQueryKey, useUpdateBook } from '@/api/generated/books/books.ts';
import type { BookDetails } from '@/api/generated/model';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { FormControlLabel, FormGroup, Switch } from '@mui/material';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

interface FlashcardAutomationSwitchesProps {
  book: BookDetails;
}

export const FlashcardAutomationSwitches = ({ book }: FlashcardAutomationSwitchesProps) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();

  const { mutate, isPending, variables } = useUpdateBook({
    mutation: {
      onSuccess: (_, { data }) => {
        queryClient.setQueryData<BookDetails>(
          getGetBookDetailsQueryKey(book.id),
          (current) =>
            current && {
              ...current,
              review_at_session_start: Boolean(data.review_at_session_start),
            }
        );
        cache.bookChanged(book.id);
      },
      onError: mutationErrorHandler(t('flashcards.errors.saveAutomation')),
    },
  });

  const checked = isPending
    ? Boolean(variables.data.review_at_session_start)
    : book.review_at_session_start;

  return (
    <FormGroup role="group" aria-label={t('flashcards.settings.title')} sx={{ gap: 1 }}>
      <FormControlLabel
        label={t('flashcards.settings.reviewAtSessionStart')}
        disabled={isPending}
        control={
          <Switch
            size="small"
            checked={checked}
            onChange={(_, enabled) =>
              mutate({ bookId: book.id, data: { review_at_session_start: enabled } })
            }
          />
        }
        slotProps={{ typography: { variant: 'body2', color: 'text.secondary' } }}
        sx={{ ml: 0 }}
      />
    </FormGroup>
  );
};
