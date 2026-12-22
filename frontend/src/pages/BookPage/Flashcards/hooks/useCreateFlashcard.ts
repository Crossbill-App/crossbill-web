import {
  useCreateFlashcardForBook,
  useCreateFlashcardForHighlight,
  useCreateFlashcardForNote,
} from '@/api/generated/flashcards/flashcards.ts';
import type { FlashcardCreateRequestOrigin, Highlight } from '@/api/generated/model';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { uniq } from 'lodash';
import { useTranslation } from 'react-i18next';

export type FlashcardSource =
  /** `highlight` is missing when the page has not loaded it, such as one made since it was opened. */
  | { kind: 'highlight'; highlightId: number; highlight?: Highlight }
  | { kind: 'note'; noteId: number }
  | { kind: 'chapter'; chapterId: number }
  | { kind: 'book' };

export interface FlashcardContent {
  question: string;
  answer: string;
}

export interface NewFlashcard {
  source: FlashcardSource;
  content: FlashcardContent;
  origin?: FlashcardCreateRequestOrigin;
}

export const sourceNoteId = (source: FlashcardSource) =>
  source.kind === 'note' ? source.noteId : undefined;

export const useCreateFlashcard = (bookId: number) => {
  const { t } = useTranslation();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();
  const forHighlight = useCreateFlashcardForHighlight();
  const forNote = useCreateFlashcardForNote();
  const forBook = useCreateFlashcardForBook();

  const send = ({ source, content, origin }: NewFlashcard) => {
    const data = { ...content, origin };
    switch (source.kind) {
      case 'highlight':
        return forHighlight.mutateAsync({ highlightId: source.highlightId, data });
      case 'note':
        // A note may link several books; file the flashcard under the one being viewed.
        return forNote.mutateAsync({ noteId: source.noteId, data: { ...data, book_id: bookId } });
      case 'chapter':
        return forBook.mutateAsync({ bookId, data: { ...data, chapter_id: source.chapterId } });
      case 'book':
        return forBook.mutateAsync({ bookId, data });
    }
  };

  /** Creates them in order, reports the failed ones in one message, and tells which were created. */
  const createFlashcards = async (flashcards: NewFlashcard[]): Promise<boolean[]> => {
    const errors: unknown[] = [];
    const created: boolean[] = [];
    for (const flashcard of flashcards) {
      try {
        await send(flashcard);
        created.push(true);
      } catch (error) {
        errors.push(error);
        created.push(false);
      }
    }

    if (errors.length > 0) {
      mutationErrorHandler(t('flashcards.errors.create', { count: errors.length }))(errors[0]);
    }
    const changedNoteIds = flashcards
      .filter((_, index) => created[index])
      .map(({ source }) => sourceNoteId(source));
    uniq(changedNoteIds).forEach((noteId) => cache.flashcardsChanged(bookId, noteId));
    return created;
  };

  const createFlashcard = async (
    source: FlashcardSource,
    content: FlashcardContent,
    origin?: FlashcardCreateRequestOrigin
  ): Promise<boolean> => {
    const [isCreated] = await createFlashcards([{ source, content, origin }]);
    return isCreated;
  };

  return {
    createFlashcard,
    createFlashcards,
    isPending: forHighlight.isPending || forNote.isPending || forBook.isPending,
  };
};
