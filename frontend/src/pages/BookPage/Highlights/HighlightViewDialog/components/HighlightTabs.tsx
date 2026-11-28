import type { Highlight } from '@/api/generated/model';
import { useGetNotesForBookSuspense } from '@/api/generated/notes/notes.ts';
import { DialogTabs, type DialogTabItem } from '@/components/dialogs/DialogTabs.tsx';
import { LinkedNotesSection } from '@/pages/BookPage/Notes/components/LinkedNotesSection.tsx';
import { useTranslation } from 'react-i18next';
import { HighlightFlashcardSection } from './HighlightFlashcardSection.tsx';

interface HighlightTabsProps {
  highlight: Highlight;
  bookId: number;
  disabled?: boolean;
}

/**
 * Tabs for a highlight's secondary content: linked notes and flashcards —
 * mirroring the tabbed composition of `NoteViewDialog` and `ChapterDetailDialog`.
 */
export const HighlightTabs = ({ highlight, bookId, disabled = false }: HighlightTabsProps) => {
  const { t } = useTranslation();
  const { data } = useGetNotesForBookSuspense(bookId, {
    highlight_id: highlight.id,
  });
  const notes = data.items;

  const tabs: DialogTabItem[] = [
    {
      key: 'notes',
      label: t('common.entities.notes'),
      count: notes.length,
      content: (
        <LinkedNotesSection
          bookId={bookId}
          target={{ kind: 'highlight', id: highlight.id, chapterId: highlight.chapter_id }}
          notes={notes}
          disabled={disabled}
        />
      ),
    },
    {
      key: 'flashcards',
      label: t('common.entities.flashcards'),
      count: highlight.flashcards.length,
      content: (
        <HighlightFlashcardSection highlight={highlight} bookId={bookId} disabled={disabled} />
      ),
    },
  ];

  return <DialogTabs tabs={tabs} />;
};
