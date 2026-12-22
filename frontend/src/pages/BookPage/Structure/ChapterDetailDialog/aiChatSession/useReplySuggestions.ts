import { head, last, uniqueId } from 'lodash';
import { useState } from 'react';

type Listed<Suggestion> = Suggestion & { id: string };

interface ReplySuggestionsOptions {
  /** Moves the focus to a suggestion that is on the list. */
  focusSuggestion: (id: string) => void;
  /** The last suggestion was rejected, and the focus with it. */
  onEmptied: () => void;
}

/** What has become of the suggestions a reply came with; `suggested` is read once. */
export const useReplySuggestions = <Suggestion extends object>(
  suggested: Suggestion[],
  { focusSuggestion, onEmptied }: ReplySuggestionsOptions
) => {
  const [suggestions, setSuggestions] = useState(() =>
    suggested.map((item): Listed<Suggestion> => ({ ...item, id: uniqueId('suggestion-') }))
  );

  const change = (id: string, changes: Partial<Suggestion>) =>
    setSuggestions((current) =>
      current.map((suggestion) =>
        suggestion.id === id ? { ...suggestion, ...changes } : suggestion
      )
    );

  const reject = (rejectedId: string) => {
    const index = suggestions.findIndex(({ id }) => id === rejectedId);
    const neighbour = head(suggestions.slice(index + 1)) ?? last(suggestions.slice(0, index));
    if (neighbour) focusSuggestion(neighbour.id);
    else onEmptied();
    setSuggestions((current) => current.filter(({ id }) => id !== rejectedId));
  };

  return { suggestions, change, reject };
};
