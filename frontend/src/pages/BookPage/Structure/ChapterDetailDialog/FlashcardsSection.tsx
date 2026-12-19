import { useGetChapterFlashcardSuggestions } from '@/api/generated/flashcards/flashcards.ts';
import type {
  ChapterFlashcardSuggestions,
  ChapterWithHighlights,
  Flashcard,
  FlashcardSuggestionItem,
} from '@/api/generated/model';
import type { FlashcardWithContext } from '@/components/features/flashcards/FlashcardChapterList.tsx';
import { FlashcardSection } from '@/pages/BookPage/Flashcards/FlashcardSection.tsx';
import type { SuggestionGroup } from '@/pages/BookPage/Flashcards/hooks/useAIFlashcardSuggestions.ts';
import { flatMap } from 'lodash';
import { useMemo } from 'react';

const groupedByKind = ({
  terms,
  ideas,
}: ChapterFlashcardSuggestions): SuggestionGroup<FlashcardSuggestionItem>[] => [
  { heading: 'flashcards.aiSuggestions.terms', suggestions: terms },
  { heading: 'flashcards.aiSuggestions.ideas', suggestions: ideas },
];

interface FlashcardsSectionProps {
  chapter: ChapterWithHighlights;
  bookId: number;
  bookFlashcards?: Flashcard[];
}

export const FlashcardsSection = ({ chapter, bookId, bookFlashcards }: FlashcardsSectionProps) => {
  const { refetch } = useGetChapterFlashcardSuggestions(chapter.id, {
    query: { enabled: false, select: groupedByKind },
  });

  const flashcardsWithContext = useMemo((): FlashcardWithContext[] => {
    const highlightFlashcards = flatMap(chapter.highlights, (highlight) =>
      highlight.flashcards.map((flashcard) => ({
        ...flashcard,
        highlight,
        chapterName: chapter.name,
        chapterId: chapter.id,
        tags: highlight.tags,
      }))
    );

    const chapterLinkedFlashcards: FlashcardWithContext[] = (bookFlashcards ?? [])
      .filter((fc) => fc.chapter_id === chapter.id)
      .map((fc) => ({
        ...fc,
        highlight: null,
        chapterName: chapter.name,
        chapterId: chapter.id,
        tags: [],
      }));

    return [...highlightFlashcards, ...chapterLinkedFlashcards];
  }, [chapter, bookFlashcards]);

  return (
    <FlashcardSection
      flashcards={flashcardsWithContext}
      bookId={bookId}
      source={{ kind: 'chapter', chapterId: chapter.id }}
      refetchSuggestions={refetch}
    />
  );
};
