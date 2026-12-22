import type {
  Bookmark,
  ChapterDigestResponse,
  ChapterWithHighlights,
  Flashcard,
  TagInBook,
} from '@/api/generated/model';
import { useGetNotesForBookSuspense } from '@/api/generated/notes/notes.ts';
import { FadeInOut } from '@/components/animations/FadeInOut.tsx';
import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { CommonDialogTitle } from '@/components/dialogs/CommonDialogTitle.tsx';
import { DialogTabs, type DialogTabItem } from '@/components/dialogs/DialogTabs.tsx';
import { ProgressBar } from '@/components/dialogs/ProgressBar.tsx';
import { useDialogHorizontalNavigation } from '@/components/dialogs/useDialogHorizontalNavigation.ts';
import type { UrlEntityDialogController } from '@/components/dialogs/useUrlEntityDialog.ts';
import { RelatedContentStrip } from '@/components/search/RelatedContentSection.tsx';
import { useRecordAnalyticsEventOnShow } from '@/lib/analytics.ts';
import { LinkedNotesSection } from '@/pages/BookPage/Notes/components/LinkedNotesSection.tsx';
import { NoteEditorDialog } from '@/pages/BookPage/Notes/NoteEditorDialog';
import { Box } from '@mui/material';
import { sumBy } from 'lodash';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AIChatSessionDialog } from './AIChatSessionDialog.tsx';
import {
  DISCUSSION_VARIANT,
  QUESTION_DISCUSSION_VARIANT,
  QUIZ_VARIANT,
  type DigestQuestionTarget,
} from './aiChatSessionVariants.ts';
import { ChapterGistSection } from './ChapterGistSection.tsx';
import { ChapterQuestionsSection } from './ChapterQuestionsSection.tsx';
import { ChapterToolbar } from './ChapterToolbar.tsx';
import { DigestSummarySection } from './DigestSummarySection.tsx';
import { FlashcardsSection } from './FlashcardsSection.tsx';
import { HighlightsSection } from './HighlightsSection.tsx';

interface ChapterDetailDialogProps {
  controller: UrlEntityDialogController<ChapterWithHighlights>;
  bookId: number;
  digestByChapterId: Record<number, ChapterDigestResponse | undefined>;
  bookmarksByHighlightId: Record<number, Bookmark>;
  availableTags: TagInBook[];
  bookFlashcards?: Flashcard[];
}

interface ChapterDetailContentProps extends Omit<
  ChapterDetailDialogProps,
  'controller' | 'digestByChapterId'
> {
  chapter: ChapterWithHighlights;
  digestSummary: ChapterDigestResponse | undefined;
  activeTab: number;
  onTabChange: (index: number) => void;
  onStartQuiz: () => void;
  onStartDiscussion: () => void;
  onDiscussQuestion: (questionId: number) => void;
}

/** Everything that reads chapter data, so its loading suspends inside the dialog. */
const ChapterDetailContent = ({
  chapter,
  bookId,
  digestSummary,
  bookmarksByHighlightId,
  availableTags,
  bookFlashcards,
  activeTab,
  onTabChange,
  onStartQuiz,
  onStartDiscussion,
  onDiscussQuestion,
}: ChapterDetailContentProps) => {
  const { t } = useTranslation();
  useRecordAnalyticsEventOnShow(
    digestSummary
      ? { name: 'chapter_digest_opened', book_id: bookId, chapter_id: chapter.id }
      : null
  );

  const { data: notesData } = useGetNotesForBookSuspense(bookId, {
    chapter_id: chapter.id,
  });
  const notes = notesData.items;

  const highlightCount = chapter.highlights.length;
  const flashcardCount = useMemo(() => {
    const fromHighlights = sumBy(chapter.highlights, (h) => h.flashcards.length);
    const fromChapter = (bookFlashcards ?? []).filter((fc) => fc.chapter_id === chapter.id).length;
    return fromHighlights + fromChapter;
  }, [chapter, bookFlashcards]);

  const tabs: DialogTabItem[] = [
    {
      key: 'questions',
      label: t('structure.chapterDetail.tabs.questions'),
      content: (
        <ChapterQuestionsSection
          chapterId={chapter.id}
          bookId={bookId}
          digestSummary={digestSummary}
          onDiscussQuestion={onDiscussQuestion}
        />
      ),
    },
    {
      key: 'notes',
      label: t('common.entities.notes'),
      count: notes.length,
      content: (
        <LinkedNotesSection
          bookId={bookId}
          target={{ kind: 'chapter', id: chapter.id }}
          notes={notes}
        />
      ),
    },
    {
      key: 'highlights',
      label: t('common.entities.highlights'),
      count: highlightCount,
      content: (
        <HighlightsSection
          chapter={chapter}
          bookId={bookId}
          bookmarksByHighlightId={bookmarksByHighlightId}
          availableTags={availableTags}
        />
      ),
    },
    {
      key: 'flashcards',
      label: t('common.entities.flashcards'),
      count: flashcardCount,
      content: (
        <FlashcardsSection chapter={chapter} bookId={bookId} bookFlashcards={bookFlashcards} />
      ),
    },
  ];

  return (
    <Box>
      <ChapterGistSection chapterId={chapter.id} chapterName={chapter.name} notes={notes} />

      <DigestSummarySection
        digestSummary={digestSummary}
        toolbar={
          <ChapterToolbar
            chapterId={chapter.id}
            bookId={bookId}
            hasDigest={!!digestSummary}
            onStartQuiz={onStartQuiz}
            onStartDiscussion={onStartDiscussion}
          />
        }
      />

      <DialogTabs tabs={tabs} activeTab={activeTab} onTabChange={onTabChange} />

      {/* Ranked against the chapter's digest, which is what the whole chapter was
          embedded as; one merged ranking belongs to the chapter, not to a tab. */}
      <RelatedContentStrip
        title={t('structure.chapterDetail.related')}
        contentType="digest"
        contentId={digestSummary?.id}
      />
    </Box>
  );
};

export const ChapterDetailDialog = ({
  controller,
  bookId,
  digestByChapterId,
  bookmarksByHighlightId,
  availableTags,
  bookFlashcards,
}: ChapterDetailDialogProps) => {
  const [quizOpen, setQuizOpen] = useState(false);
  const [discussionOpen, setDiscussionOpen] = useState(false);
  const [discussedQuestion, setDiscussedQuestion] = useState<DigestQuestionTarget | null>(null);
  // Lifted out of DialogTabs so the active tab survives chapter navigation
  // (the tab content remounts inside the chapter-keyed FadeInOut).
  const [activeTab, setActiveTab] = useState(0);
  const [discussionNoteBody, setDiscussionNoteBody] = useState<string | null>(null);

  // Callers render this dialog only while a chapter is active
  const chapter = controller.activeItem!;
  const { activeIndex, totalCount, navigateToIndex } = controller;

  const { hasNavigation, navigation } = useDialogHorizontalNavigation({
    currentIndex: activeIndex,
    totalCount,
    onNavigate: navigateToIndex,
  });

  const digestSummary = digestByChapterId[chapter.id];
  const title = <CommonDialogTitle>{chapter.name}</CommonDialogTitle>;

  return (
    <>
      <CommonDialog
        open={controller.activeId !== null}
        onClose={controller.close}
        maxWidth="md"
        title={title}
        headerElement={
          hasNavigation ? (
            <ProgressBar currentIndex={activeIndex} totalCount={totalCount} />
          ) : undefined
        }
        navigation={navigation}
        isPending={controller.isPending}
        contentKey={chapter.id}
      >
        <FadeInOut ekey={chapter.id}>
          <ChapterDetailContent
            chapter={chapter}
            bookId={bookId}
            digestSummary={digestSummary}
            bookmarksByHighlightId={bookmarksByHighlightId}
            availableTags={availableTags}
            bookFlashcards={bookFlashcards}
            activeTab={activeTab}
            onTabChange={setActiveTab}
            onStartQuiz={() => setQuizOpen(true)}
            onStartDiscussion={() => setDiscussionOpen(true)}
            onDiscussQuestion={(questionId) => setDiscussedQuestion({ questionId })}
          />
        </FadeInOut>
      </CommonDialog>
      <AIChatSessionDialog
        target={quizOpen ? { chapterId: chapter.id } : null}
        onClose={() => setQuizOpen(false)}
        bookId={bookId}
        chapterId={chapter.id}
        chapterName={chapter.name}
        variant={QUIZ_VARIANT}
      />
      <AIChatSessionDialog
        target={discussionOpen ? { chapterId: chapter.id } : null}
        onClose={() => setDiscussionOpen(false)}
        bookId={bookId}
        chapterId={chapter.id}
        chapterName={chapter.name}
        variant={DISCUSSION_VARIANT}
        onSaveNote={(content) => setDiscussionNoteBody(content)}
      />
      <AIChatSessionDialog
        target={discussedQuestion}
        onClose={() => setDiscussedQuestion(null)}
        bookId={bookId}
        chapterId={chapter.id}
        chapterName={chapter.name}
        variant={QUESTION_DISCUSSION_VARIANT}
        onSaveNote={(content) => setDiscussionNoteBody(content)}
      />
      <NoteEditorDialog
        open={discussionNoteBody !== null}
        onClose={() => setDiscussionNoteBody(null)}
        initialBody={discussionNoteBody ?? ''}
        initialChapterIds={[chapter.id]}
      />
    </>
  );
};
