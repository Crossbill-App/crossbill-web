import type {
  AIChatSessionNoteSuggestionItem,
  ChapterWithHighlights,
  Note,
} from '@/api/generated/model';
import { NoteEditorDialog } from '@/pages/BookPage/Notes/NoteEditorDialog.tsx';
import { NoteSuggestionCard } from '@/pages/BookPage/Notes/NoteSuggestionCard.tsx';
import { useState } from 'react';
import { flushSync } from 'react-dom';
import { useTranslation } from 'react-i18next';

import { ReplySuggestionSection } from './ReplySuggestionSection.tsx';
import { useReplySuggestions } from './useReplySuggestions.ts';

interface ReplySuggestion {
  suggested: AIChatSessionNoteSuggestionItem;
  /** The note it became, which the user may have changed in the editor. */
  saved?: Note;
}

/** To the suggestion itself: a saved one has no button left. */
const focusSuggestion = (id: string) => document.getElementById(id)?.focus({ preventScroll: true });

interface ReplyNoteSuggestionsProps {
  chapter: ChapterWithHighlights;
  /** What the reply came with; what becomes of each is this component's state. */
  suggested: AIChatSessionNoteSuggestionItem[];
  /** The last suggestion was rejected, and the focus with it. */
  onEmptied: () => void;
}

export const ReplyNoteSuggestions = ({
  chapter,
  suggested,
  onEmptied,
}: ReplyNoteSuggestionsProps) => {
  const { t } = useTranslation();
  const { suggestions, change, reject } = useReplySuggestions<ReplySuggestion>(
    suggested.map((item) => ({ suggested: item })),
    { focusSuggestion, onEmptied }
  );
  const [editedId, setEditedId] = useState<string | null>(null);
  const edited = suggestions.find(({ id }) => id === editedId);

  const closeEditor = () => setEditedId(null);

  const markSaved = (id: string, note: Note) => {
    // The closing editor returns focus to the Save button, which the saved card no longer has.
    flushSync(closeEditor);
    focusSuggestion(id);
    change(id, { saved: note });
  };

  if (suggestions.length === 0) return null;

  return (
    <ReplySuggestionSection title={t('notes.suggestions.title')}>
      {suggestions.map(({ id, suggested: item, saved }) => {
        const note = saved ?? item;
        return (
          <li key={id} id={id} tabIndex={-1}>
            <NoteSuggestionCard
              note={note}
              highlights={chapter.highlights.filter((highlight) =>
                note.highlight_ids.includes(highlight.id)
              )}
              isSaved={saved !== undefined}
              onSave={() => setEditedId(id)}
              onReject={() => reject(id)}
            />
          </li>
        );
      })}
      {edited && (
        <NoteEditorDialog
          open
          onClose={closeEditor}
          initialTitle={edited.suggested.title}
          initialBody={edited.suggested.body}
          initialKind={edited.suggested.kind}
          initialChapterIds={[chapter.id]}
          initialHighlightIds={edited.suggested.highlight_ids}
          onCreated={(note) => markSaved(edited.id, note)}
        />
      )}
    </ReplySuggestionSection>
  );
};
