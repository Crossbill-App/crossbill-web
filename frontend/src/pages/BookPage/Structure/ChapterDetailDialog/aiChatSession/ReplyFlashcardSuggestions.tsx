import type {
  AIChatSessionFlashcardSuggestionItem,
  ChapterWithHighlights,
} from '@/api/generated/model';
import {
  FlashcardDialog,
  type FlashcardDialogTarget,
} from '@/pages/BookPage/Flashcards/FlashcardDialog.tsx';
import {
  FlashcardSuggestionCard,
  type FlashcardSuggestionState,
} from '@/pages/BookPage/Flashcards/FlashcardSuggestionCard.tsx';
import {
  useCreateFlashcard,
  type FlashcardSource,
  type NewFlashcard,
} from '@/pages/BookPage/Flashcards/hooks/useCreateFlashcard.ts';
import { Button } from '@mui/material';
import { pick } from 'lodash';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ReplySuggestionSection } from './ReplySuggestionSection.tsx';
import { useReplySuggestions } from './useReplySuggestions.ts';

interface ReplySuggestion extends AIChatSessionFlashcardSuggestionItem {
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
  const { suggestions, change, reject } = useReplySuggestions<ReplySuggestion>(
    suggested.map((item) => ({ ...item, state: 'unsaved' })),
    { focusSuggestion, onEmptied }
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

  const save = async (accepted: typeof suggestions) => {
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

  const edit = (suggestion: (typeof suggestions)[number]) =>
    setDialogTarget({
      mode: 'suggestion',
      source: sourceOf(suggestion, chapter),
      suggestion,
      onSaved: (saved) => {
        focusSuggestion(suggestion.id);
        change(suggestion.id, { ...saved, state: 'saved' });
      },
    });

  if (suggestions.length === 0) return null;

  return (
    <ReplySuggestionSection
      title={t('flashcards.aiSuggestions.title')}
      action={
        offered.length > 1 && (
          <Button size="small" onClick={() => void save(offered)} disabled={isSaving}>
            {t('flashcards.aiSuggestions.saveAll')}
          </Button>
        )
      }
    >
      {suggestions.map((suggestion) => (
        <li key={suggestion.id} id={suggestion.id}>
          <FlashcardSuggestionCard
            question={suggestion.question}
            answer={suggestion.answer}
            sourceHighlightText={sourceHighlightText(suggestion)}
            state={suggestion.state}
            onAccept={() => void save([suggestion])}
            onEdit={() => edit(suggestion)}
            onReject={() => reject(suggestion.id)}
          />
        </li>
      ))}
      {dialogTarget && (
        <FlashcardDialog
          bookId={bookId}
          target={dialogTarget}
          onClose={() => setDialogTarget(null)}
        />
      )}
    </ReplySuggestionSection>
  );
};
