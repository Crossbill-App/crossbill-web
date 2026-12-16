import type {
  BookDetails,
  ChapterWithHighlights,
  Flashcard,
  Highlight,
  TagGroupInBook,
  TagInBook,
} from '@/api/generated/model';
import { EmptyPage } from '@/components/emptyPage/EmptyPage.tsx';
import {
  FlashcardChapterList,
  type FlashcardChapterData,
  type FlashcardWithContext,
} from '@/components/features/flashcards/FlashcardChapterList.tsx';
import { SearchBar } from '@/components/inputs/SearchBar.tsx';
import { PageHeader } from '@/components/layout/PageHeader.tsx';
import { useBookPage } from '@/pages/BookPage/BookPageContext';
import { FilteredEmptyState } from '@/pages/BookPage/common/FilteredEmptyState.tsx';
import { SortToggle } from '@/pages/BookPage/common/SortToggle.tsx';
import { useBookTabFilters } from '@/pages/BookPage/common/useBookTabFilters.ts';
import { BOOK_PAGE_LABELS } from '@/pages/BookPage/navigation/bookPageRoutes.ts';
import { ChapterNav, type ChapterNavigationData } from '@/pages/BookPage/navigation/ChapterNav.tsx';
import { AddIcon, SettingsIcon } from '@/theme/Icons.tsx';
import { Box, Divider, IconButton } from '@mui/material';
import { flatMap } from 'lodash';
import { useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { SidebarFab } from '../common/SidebarFab.tsx';
import { SidebarDrawer, type SidebarTab } from '../navigation/SidebarDrawer.tsx';
import { SidebarSectionHeader } from '../navigation/SidebarSectionHeader.tsx';
import { TagsList } from '../navigation/TagsList/TagsList.tsx';
import { FlashcardDialog, type FlashcardDialogTarget } from './FlashcardDialog.tsx';
import { ReviewButton } from './ReviewButton.tsx';
import { SessionStartReviewSwitch } from './SessionStartReviewSwitch.tsx';

const BOOK_FLASHCARDS_KEY = -1;

export const FlashcardsPage = () => {
  const { t } = useTranslation();
  const { book, isDesktop, leftSidebarEl, rightSidebarEl, fabContainerEl } = useBookPage();

  const {
    queryText,
    selectedTagId,
    handleSearch,
    handleTagClick,
    handleChapterClick,
    clearFilters,
  } = useBookTabFilters('/book/$bookId/flashcards');
  const [isReversed, setIsReversed] = useState(false);
  const [dialogTarget, setDialogTarget] = useState<FlashcardDialogTarget | null>(null);
  const [sidebarDrawerOpen, setSidebarDrawerOpen] = useState(false);

  const bookChapters = book.chapters;

  // Build a map of chapter IDs to chapter names for resolving chapter-linked flashcards
  const chapterNameMap = useMemo(() => {
    const map: Record<number, string> = {};
    for (const ch of bookChapters) {
      map[ch.id] = ch.name || t('common.fallbacks.unknownChapter');
    }
    return map;
  }, [bookChapters, t]);

  // Extract all flashcards with context from book chapters
  const allFlashcardsWithContext = useMemo((): FlashcardWithContext[] => {
    const highlightFlashcards = flatMap(bookChapters, (chapter: ChapterWithHighlights) =>
      flatMap(chapter.highlights, (highlight: Highlight) =>
        highlight.flashcards.map((flashcard: Flashcard) => ({
          ...flashcard,
          highlight: highlight,
          chapterName: chapter.name || t('common.fallbacks.unknownChapter'),
          chapterId: chapter.id,
          tags: highlight.tags,
        }))
      )
    );

    // book_flashcards includes both truly book-level (no chapter_id) and
    // chapter-linked (chapter_id set, highlight_id null) flashcards
    const bookLevelFlashcards: FlashcardWithContext[] = (book.book_flashcards ?? []).map((fc) => ({
      ...fc,
      highlight: null,
      // Heading for the group of flashcards tied to no chapter. Named for what the
      // group is rather than for the API's `book_flashcards`, which read as a
      // chapter with an odd name under the same heading style as the real ones.
      chapterName: fc.chapter_id
        ? (chapterNameMap[fc.chapter_id] ?? t('common.fallbacks.unknownChapter'))
        : t('flashcards.page.notInAChapter'),
      chapterId: fc.chapter_id ?? null,
      tags: [],
    }));

    return [...highlightFlashcards, ...bookLevelFlashcards];
  }, [bookChapters, book.book_flashcards, chapterNameMap, t]);

  // Filter flashcards by tag and search
  const filteredFlashcards = useMemo((): FlashcardWithContext[] => {
    let result = allFlashcardsWithContext;

    // Filter by tag
    if (selectedTagId) {
      result = result.filter((fc) => fc.tags.some((tag) => tag.id === selectedTagId));
    }

    // Filter by search (question or answer)
    if (queryText) {
      const lowerSearch = queryText.toLowerCase();
      result = result.filter(
        (fc) =>
          fc.question.toLowerCase().includes(lowerSearch) ||
          fc.answer.toLowerCase().includes(lowerSearch)
      );
    }

    return result;
  }, [allFlashcardsWithContext, selectedTagId, queryText]);

  // Group flashcards by chapter
  const flashcardChapters = useMemo((): FlashcardChapterData[] => {
    const grouped: Partial<Record<number, FlashcardWithContext[]>> = {};
    for (const fc of filteredFlashcards) {
      const key = fc.chapterId ?? BOOK_FLASHCARDS_KEY;
      if (!grouped[key]) {
        grouped[key] = [];
      }
      grouped[key]!.push(fc);
    }

    // Separate book-level flashcards from chapter flashcards
    const bookFlashcardsGroup = grouped[BOOK_FLASHCARDS_KEY];
    delete grouped[BOOK_FLASHCARDS_KEY];

    const chapterResults: FlashcardChapterData[] = Object.entries(grouped)
      .filter((entry): entry is [string, FlashcardWithContext[]] => entry[1] !== undefined)
      .map(([chapterId, flashcards]) => ({
        id: Number(chapterId),
        name: flashcards[0].chapterName,
        flashcards,
      }));

    // Append book-level flashcards at the end
    if (bookFlashcardsGroup && bookFlashcardsGroup.length > 0) {
      chapterResults.push({
        id: BOOK_FLASHCARDS_KEY,
        name: t('flashcards.page.notInAChapter'),
        listLabel: t('flashcards.page.notInAChapterListLabel'),
        flashcards: bookFlashcardsGroup,
      });
    }

    if (isReversed) {
      return [...chapterResults].reverse().map((chapter) => ({
        ...chapter,
        flashcards: [...chapter.flashcards].reverse(),
      }));
    }

    return chapterResults;
  }, [filteredFlashcards, isReversed, t]);

  const filtersActive = !!queryText || !!selectedTagId;
  const nothingYet = filteredFlashcards.length === 0 && !filtersActive;
  const emptyState = filtersActive ? (
    <FilteredEmptyState
      message={t('flashcards.page.filteredEmpty')}
      onClearFilters={() => clearFilters()}
    />
  ) : (
    <EmptyPage>{t('flashcards.shared.empty')}</EmptyPage>
  );

  const navData = useFlashcardsPageData(
    allFlashcardsWithContext,
    flashcardChapters,
    bookChapters,
    book.tags
  );

  const sidebarTabs = useFlashcardsSidebarTabs({
    navChapters: navData.chapters,
    tags: navData.tags,
    tagGroups: book.tag_groups,
    book,
    selectedTagId,
    handleChapterClick,
    handleTagClick,
    setSidebarDrawerOpen,
  });

  return (
    <>
      {/* Desktop: portal Tags into left sidebar */}
      {isDesktop &&
        leftSidebarEl &&
        createPortal(
          <FlashcardsSidebar
            tags={navData.tags}
            tagGroups={book.tag_groups}
            bookId={book.id}
            selectedTagId={selectedTagId}
            onTagClick={handleTagClick}
          />,
          leftSidebarEl
        )}

      <PageHeader
        title={BOOK_PAGE_LABELS.flashcards}
        search={
          !nothingYet && (
            <SearchBar
              onSearch={handleSearch}
              placeholder={t('flashcards.page.searchPlaceholder')}
              initialValue={queryText}
            />
          )
        }
        count={{ value: filteredFlashcards.length, unit: 'flashcards' }}
        sort={
          !nothingYet && (
            <SortToggle isReversed={isReversed} onToggle={() => setIsReversed(!isReversed)} />
          )
        }
        action={
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <ReviewButton bookId={book.id} />
            <IconButton
              aria-label={t('flashcards.actions.new')}
              color="primary"
              onClick={() => setDialogTarget({ mode: 'create', source: { kind: 'book' } })}
            >
              <AddIcon />
            </IconButton>
          </Box>
        }
      />

      {/* Content */}
      <FlashcardChapterList
        chapters={flashcardChapters}
        bookId={book.id}
        emptyState={emptyState}
        onEditFlashcard={(flashcard) => setDialogTarget({ mode: 'edit', flashcard })}
      />

      {isDesktop
        ? rightSidebarEl &&
          createPortal(
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <Box>
                <SidebarSectionHeader icon={SettingsIcon} title={t('flashcards.settings.title')} />
                <SessionStartReviewSwitch book={book} />
              </Box>
              <ChapterNav chapters={navData.chapters} onChapterClick={handleChapterClick} />
            </Box>,
            rightSidebarEl
          )
        : null}

      {!isDesktop && (
        <>
          {fabContainerEl &&
            createPortal(
              <SidebarFab
                activeFilterCount={selectedTagId ? 1 : 0}
                onClick={() => setSidebarDrawerOpen(true)}
              />,
              fabContainerEl
            )}
          <SidebarDrawer
            open={sidebarDrawerOpen}
            onClose={() => setSidebarDrawerOpen(false)}
            tabs={sidebarTabs}
          />
        </>
      )}

      {dialogTarget && (
        <FlashcardDialog
          bookId={book.id}
          target={dialogTarget}
          onClose={() => setDialogTarget(null)}
        />
      )}
    </>
  );
};

// --- Extracted subcomponents ---

interface FlashcardsSidebarProps {
  tags: TagInBook[];
  tagGroups: TagGroupInBook[];
  bookId: number;
  selectedTagId: number | undefined;
  onTagClick: (tagId: number | null) => void;
}

const FlashcardsSidebar = ({
  tags,
  tagGroups,
  bookId,
  selectedTagId,
  onTagClick,
}: FlashcardsSidebarProps) => (
  <>
    <Divider sx={{ mb: 4 }} />
    <TagsList
      tags={tags}
      tagGroups={tagGroups}
      bookId={bookId}
      selectedTag={selectedTagId}
      onTagClick={onTagClick}
      hideEmptyGroups
    />
  </>
);

interface UseFlashcardsSidebarTabsParams {
  navChapters: ChapterNavigationData[];
  tags: TagInBook[];
  tagGroups: TagGroupInBook[];
  book: BookDetails;
  selectedTagId: number | undefined;
  handleChapterClick: (chapterId: number) => void;
  handleTagClick: (tagId: number | null) => void;
  setSidebarDrawerOpen: (open: boolean) => void;
}

const useFlashcardsSidebarTabs = ({
  navChapters,
  tags,
  tagGroups,
  book,
  selectedTagId,
  handleChapterClick,
  handleTagClick,
  setSidebarDrawerOpen,
}: UseFlashcardsSidebarTabsParams): SidebarTab[] => {
  const { t } = useTranslation();
  return useMemo(
    () => [
      {
        label: t('common.entities.chapters'),
        content: (
          <ChapterNav
            chapters={navChapters}
            onChapterClick={(id) => {
              handleChapterClick(id);
              setSidebarDrawerOpen(false);
            }}
            hideTitle
          />
        ),
      },
      {
        label: t('common.entities.tags'),
        content: (
          <TagsList
            tags={tags}
            tagGroups={tagGroups}
            bookId={book.id}
            selectedTag={selectedTagId}
            onTagClick={(id) => {
              handleTagClick(id);
              setSidebarDrawerOpen(false);
            }}
            hideTitle
            hideEmptyGroups
          />
        ),
      },
      {
        label: t('flashcards.settings.title'),
        content: <SessionStartReviewSwitch book={book} />,
      },
    ],
    [
      navChapters,
      tags,
      handleChapterClick,
      tagGroups,
      book,
      selectedTagId,
      handleTagClick,
      setSidebarDrawerOpen,
      t,
    ]
  );
};

// --- Private hooks ---

const useFlashcardsPageData = (
  allFlashcardsWithContext: FlashcardWithContext[],
  chapters: FlashcardChapterData[],
  bookChapters: ChapterWithHighlights[],
  tagsInBook: TagInBook[] | undefined
) => {
  const tagsWithFlashcards = useMemo(() => {
    if (!tagsInBook) return [];

    const tagIdsWithFlashcards = new Set<number>();
    allFlashcardsWithContext.forEach((fc) =>
      fc.tags.forEach((tag) => tagIdsWithFlashcards.add(tag.id))
    );

    return tagsInBook.filter((tag) => tagIdsWithFlashcards.has(tag.id));
  }, [tagsInBook, allFlashcardsWithContext]);

  // The sidebar carries both counts on both tabs, so a chapter reads the same
  // wherever it is listed. Highlights are not on `FlashcardChapterData`, so
  // they come from the book; the "Not in a chapter" bucket matches none and
  // gets no highlight count.
  const navChapters: ChapterNavigationData[] = useMemo(() => {
    const highlightCountById = new Map(bookChapters.map((ch) => [ch.id, ch.highlights.length]));
    return chapters.map((ch) => ({
      id: ch.id,
      name: ch.name,
      highlightCount: highlightCountById.get(ch.id) ?? 0,
      flashcardCount: ch.flashcards.length,
    }));
  }, [chapters, bookChapters]);

  return {
    chapters: navChapters,
    tags: tagsWithFlashcards,
  };
};
