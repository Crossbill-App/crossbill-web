import type {
  CollectionResponseFlashcardSuggestionItem,
  FlashcardSuggestionItem,
} from '@/api/generated/model';
import { useSnackbar } from '@/context/SnackbarContext.tsx';
import { uniqueId } from 'lodash';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

/** A Flashcard Suggestion on the list; the server gives it no id of its own. */
export interface ListedSuggestion extends FlashcardSuggestionItem {
  id: string;
}

export interface SuggestionsResult {
  data?: CollectionResponseFlashcardSuggestionItem;
  error: unknown;
}

export const useAIFlashcardSuggestions = (refetch: () => Promise<SuggestionsResult>) => {
  const { t } = useTranslation();
  const { showSnackbar } = useSnackbar();
  const [isLoading, setIsLoading] = useState(false);
  const [suggestions, setSuggestions] = useState<ListedSuggestion[]>([]);

  const fetchSuggestions = async () => {
    setIsLoading(true);
    try {
      const { data, error } = await refetch();
      if (error) throw error;
      if (data?.items) {
        setSuggestions(data.items.map((item) => ({ ...item, id: uniqueId('suggestion-') })));
      }
    } catch (error) {
      console.error('Failed to fetch flashcard suggestions:', error);
      showSnackbar(t('common.errors.fetchFlashcardSuggestions'), 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const takeOffTheList = (id: string) => {
    setSuggestions((prev) => prev.filter((suggestion) => suggestion.id !== id));
  };

  return {
    isLoading,
    suggestions,
    fetchSuggestions,
    rejectSuggestion: takeOffTheList,
    suggestionSaved: takeOffTheList,
  };
};
