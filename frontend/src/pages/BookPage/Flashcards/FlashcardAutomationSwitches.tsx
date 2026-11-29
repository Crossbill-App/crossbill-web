import { getGetBookDetailsQueryKey, useUpdateBook } from '@/api/generated/books/books.ts';
import type { BookDetails } from '@/api/generated/model';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { FormControlLabel, FormGroup, Switch } from '@mui/material';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

type AutomationField = 'auto_generate_flashcards' | 'review_at_session_start';

interface FlashcardAutomationSwitchesProps {
  book: BookDetails;
}

export const FlashcardAutomationSwitches = ({ book }: FlashcardAutomationSwitchesProps) => {
  const { t } = useTranslation();
  return (
    <FormGroup
      role="group"
      aria-label={t('flashcards.automation.groupLabel')}
      sx={{ flexDirection: { xs: 'column', sm: 'row' }, columnGap: 3, mb: 3 }}
    >
      <AutomationSwitch
        book={book}
        field="auto_generate_flashcards"
        label={t('flashcards.automation.autoGenerate')}
      />
      <AutomationSwitch
        book={book}
        field="review_at_session_start"
        label={t('flashcards.automation.reviewAtSessionStart')}
      />
    </FormGroup>
  );
};

interface AutomationSwitchProps {
  book: BookDetails;
  field: AutomationField;
  label: string;
}

const AutomationSwitch = ({ book, field, label }: AutomationSwitchProps) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();

  const { mutate, isPending, variables } = useUpdateBook({
    mutation: {
      onSuccess: (_, { data }) => {
        queryClient.setQueryData<BookDetails>(
          getGetBookDetailsQueryKey(book.id),
          (current) => current && { ...current, [field]: data[field] }
        );
        cache.bookChanged(book.id);
      },
      onError: mutationErrorHandler(t('flashcards.errors.saveAutomation')),
    },
  });

  const checked = isPending ? Boolean(variables.data[field]) : book[field];

  return (
    <FormControlLabel
      label={label}
      disabled={isPending}
      control={
        <Switch
          size="small"
          checked={checked}
          onChange={(_, enabled) => mutate({ bookId: book.id, data: { [field]: enabled } })}
        />
      }
      slotProps={{ typography: { variant: 'body2', color: 'text.secondary' } }}
    />
  );
};
