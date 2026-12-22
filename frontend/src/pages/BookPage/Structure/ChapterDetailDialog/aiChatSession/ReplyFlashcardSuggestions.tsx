import type {
  AIChatSessionFlashcardSuggestionItem,
  ChapterWithHighlights,
} from '@/api/generated/model';
import { CardList } from '@/components/CardList.tsx';
import {
  FlashcardDialog,
  type FlashcardDialogTarget,
} from '@/pages/BookPage/Flashcards/FlashcardDialog.tsx';
import {
  FlashcardSuggestionCard,
  type FlashcardSuggestionState,
} from '@/pages/BookPage/Flashcards/FlashcardSuggestionCard.tsx';
import {
  listedSuggestion,
  type ListedSuggestion,
} from '@/pages/BookPage/Flashcards/hooks/useAIFlashcardSuggestions.ts';
import {
  useCreateFlashcard,
  type FlashcardSource,
  type NewFlashcard,
} from '@/pages/BookPage/Flashcards/hooks/useCreateFlashcard.ts';
import { Box, Button, Typography } from '@mui/material';
import { head, last, pick } from 'lodash';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

interface ReplySuggestion extends AIChatSessionFlashcardSuggestionItem, ListedSuggestion {
  state: FlashcardSuggestionState;
}

const sourceOf = (
  { highlight_id: highlightId }: AIChatSessionFlashcardSuggestionItem,
  { id: chapterId, highlights }: ChapterWithHighlights
): FlashcardSource =>
  highlightId === null
    ? { kind: 'chapter', chapterId }
    : {
        kind: 'highlight',
        highlightId,
        highlight: highlights.find(({ id }) => id === highlightId),
      };

/** To the question of a suggestion, the one button it keeps in every state. */
const focusSuggestion = (id: string) =>
  document.getElementById(id)?.querySelector('button')?.focus({ preventScroll: true });

interface ReplyFlashcardSuggestionsProps {
  bookId: number;
  chapter: ChapterWithHighlights;
  /** What the reply came with; what becomes of each is this component's state. */
  suggested: AIChatSessionFlashcardSuggestionItem[];
  /** The last suggestion was rejected, and the focus with it. */
  onEmptied: () => void;
}

export const ReplyFlashcardSuggestions = ({
  bookId,
  chapter,
  suggested,
  onEmptied,
}: ReplyFlashcardSuggestionsProps) => {
  const { t } = useTranslation();
  const headingId = useId();
  const [suggestions, setSuggestions] = useState(() =>
    suggested.map((item): ReplySuggestion => ({ ...listedSuggestion(item), state: 'unsaved' }))
  );
  const [dialogTarget, setDialogTarget] = useState<FlashcardDialogTarget | null>(null);
  const { createFlashcards } = useCreateFlashcard(bookId);

  const offered = suggestions.filter(({ state }) => state !== 'saved');
  const isSaving = suggestions.some(({ state }) => state === 'saving');

  const sourceHighlightText = (suggestion: ReplySuggestion) => {
    const source = sourceOf(suggestion, chapter);
    return source.kind === 'highlight'
      ? (source.highlight?.text ?? t('flashcards.aiSuggestions.fromHighlight'))
      : undefined;
  };

  const change = (id: string, changes: Partial<ReplySuggestion>) =>
    setSuggestions((current) =>
      current.map((suggestion) =>
        suggestion.id === id ? { ...suggestion, ...changes } : suggestion
      )
    );

  const save = async (accepted: ReplySuggestion[]) => {
    focusSuggestion(accepted[0].id);
    accepted.forEach(({ id }) => change(id, { state: 'saving' }));
    const created = await createFlashcards(
      accepted.map((suggestion): NewFlashcard => ({
        source: sourceOf(suggestion, chapter),
        content: pick(suggestion, 'question', 'answer'),
        origin: 'generated',
      }))
    );
    accepted.forEach(({ id }, index) =>
      change(id, { state: created[index] ? 'saved' : 'unsaved' })
    );
  };

  const edit = (suggestion: ReplySuggestion) =>
    setDialogTarget({
      mode: 'suggestion',
      source: sourceOf(suggestion, chapter),
      suggestion,
      onSaved: (saved) => {
        focusSuggestion(suggestion.id);
        change(suggestion.id, { ...saved, state: 'saved' });
      },
    });

  const reject = (index: number) => {
    const neighbour = head(suggestions.slice(index + 1)) ?? last(suggestions.slice(0, index));
    if (neighbour) focusSuggestion(neighbour.id);
    else onEmptied();
    setSuggestions((current) => current.filter(({ id }) => id !== suggestions[index].id));
  };

  if (suggestions.length === 0) return null;

  return (
    <Box component="section" aria-labelledby={headingId}>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 1 }}>
        <Typography id={headingId} variant="subtitle2" sx={{ color: 'text.secondary' }}>
          {t('flashcards.aiSuggestions.title')}
        </Typography>
        {offered.length > 1 && (
          <Button size="small" onClick={() => void save(offered)} disabled={isSaving}>
            {t('flashcards.aiSuggestions.saveAll')}
          </Button>
        )}
      </Box>
      <CardList>
        {suggestions.map((suggestion, index) => (
          <li key={suggestion.id} id={suggestion.id}>
            <FlashcardSuggestionCard
              question={suggestion.question}
              answer={suggestion.answer}
              sourceHighlightText={sourceHighlightText(suggestion)}
              state={suggestion.state}
              onAccept={() => void save([suggestion])}
              onEdit={() => edit(suggestion)}
              onReject={() => reject(index)}
            />
          </li>
        ))}
      </CardList>
      {dialogTarget && (
        <FlashcardDialog
          bookId={bookId}
          target={dialogTarget}
          onClose={() => setDialogTarget(null)}
        />
      )}
    </Box>
  );
};
