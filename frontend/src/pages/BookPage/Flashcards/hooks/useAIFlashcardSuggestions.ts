import type {
  CollectionResponseFlashcardSuggestionItem,
  FlashcardSuggestionItem,
} from '@/api/generated/model';
import { useSnackbar } from '@/context/SnackbarContext.tsx';
import type { ParseKeys } from 'i18next';
import { uniqueId } from 'lodash';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

/** A Flashcard Suggestion on the list; the server gives it no id of its own. */
export interface ListedSuggestion extends FlashcardSuggestionItem {
  id: string;
}

export const listedSuggestion = <Item extends FlashcardSuggestionItem>(
  item: Item
): Item & ListedSuggestion => ({
  ...item,
  id: uniqueId('suggestion-'),
});

/** Suggestions shown together, under their heading if they have one. */
export interface SuggestionGroup<Suggestion = ListedSuggestion> {
  heading?: ParseKeys;
  suggestions: Suggestion[];
}

export interface SuggestionsResult {
  data?: SuggestionGroup<FlashcardSuggestionItem>[];
  error: unknown;
}

/** The suggestions of a highlight or a note, which come in one group without a heading. */
export const ungroupedSuggestions = ({
  items,
}: CollectionResponseFlashcardSuggestionItem): SuggestionGroup<FlashcardSuggestionItem>[] => [
  { suggestions: items },
];

const withoutEmptyGroups = <Suggestion>(groups: SuggestionGroup<Suggestion>[]) =>
  groups.filter((group) => group.suggestions.length > 0);

export const useAIFlashcardSuggestions = (refetch: () => Promise<SuggestionsResult>) => {
  const { t } = useTranslation();
  const { showSnackbar } = useSnackbar();
  const [isLoading, setIsLoading] = useState(false);
  const [groups, setGroups] = useState<SuggestionGroup[]>([]);

  const fetchSuggestions = async () => {
    setIsLoading(true);
    try {
      const { data, error } = await refetch();
      if (error) throw error;
      if (data) {
        setGroups(
          withoutEmptyGroups(data).map(({ heading, suggestions }) => ({
            heading,
            suggestions: suggestions.map(listedSuggestion),
          }))
        );
      }
    } catch (error) {
      console.error('Failed to fetch flashcard suggestions:', error);
      showSnackbar(t('common.errors.fetchFlashcardSuggestions'), 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const takeOffTheList = (id: string) => {
    setGroups((prev) =>
      withoutEmptyGroups(
        prev.map((group) => ({
          ...group,
          suggestions: group.suggestions.filter((suggestion) => suggestion.id !== id),
        }))
      )
    );
  };

  return {
    isLoading,
    groups,
    fetchSuggestions,
    rejectSuggestion: takeOffTheList,
    suggestionSaved: takeOffTheList,
  };
};
