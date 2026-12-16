import { useSearchBookHighlights } from '@/api/generated/highlights/highlights.ts';
import type {
  Bookmark,
  ChapterWithHighlights,
  Highlight,
  TagGroupInBook,
  TagInBook,
} from '@/api/generated/model';
import { useGetTags } from '@/api/generated/tags/tags.ts';
import { scrollToElementWithHighlight } from '@/components/animations/scrollUtils';
import { EmptyPage } from '@/components/emptyPage/EmptyPage.tsx';
import { SearchBar } from '@/components/inputs/SearchBar.tsx';
import { PageHeader } from '@/components/layout/PageHeader.tsx';
import { useResetOnChange } from '@/hooks/useResetOnChange.ts';
import { useBookPage } from '@/pages/BookPage/BookPageContext';
import { FilteredEmptyState } from '@/pages/BookPage/common/FilteredEmptyState.tsx';
import {
  filterChaptersByHighlightDate,
  parseDateSearchParam,
  type HighlightDateRange,
} from '@/pages/BookPage/common/highlightDates.ts';
import { SortToggle } from '@/pages/BookPage/common/SortToggle.tsx';
import { useBookTabFilters } from '@/pages/BookPage/common/useBookTabFilters.ts';
import { useHighlightDialog } from '@/pages/BookPage/Highlights/hooks/useHighlightDialog.ts';
import { BOOK_PAGE_LABELS } from '@/pages/BookPage/navigation/bookPageRoutes.ts';
import { useNoteCountsByHighlight } from '@/pages/BookPage/Notes/hooks/useNoteCountsByHighlight.ts';
import { Box, Divider } from '@mui/material';
import { useLocation, useNavigate, useSearch } from '@tanstack/react-router';
import { keyBy, sumBy } from 'lodash';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { SidebarFab } from '../common/SidebarFab.tsx';
import { BookmarkList } from '../navigation/BookmarkList.tsx';
import { ChapterNav, type ChapterNavigationData } from '../navigation/ChapterNav.tsx';
import { HighlightLabelsList } from '../navigation/HighlightLabelsList.tsx';
import { SidebarDrawer, type SidebarTab } from '../navigation/SidebarDrawer.tsx';
import { TagsList } from '../navigation/TagsList/TagsList.tsx';
import { HighlightDateFilter } from './HighlightDateFilter.tsx';
import { HighlightsList, type ChapterData } from './HighlightsList.tsx';
import { HighlightViewDialog } from './HighlightViewDialog';

export const HighlightsPage = () => {
  const { t } = useTranslation();
  const { book, isDesktop, leftSidebarEl, rightSidebarEl, fabContainerEl } = useBookPage();

  const {
    queryText: urlQueryText,
    labelColor: urlLabelColor,
    from: dateFrom,
    to: dateTo,
  } = useSearch({ from: '/book/$bookId/highlights' });
  const locationSearch = useLocation({ select: (location) => location.searchStr });
  const navigate = useNavigate({ from: '/book/$bookId/highlights' });

  const {
    queryText,
    selectedTagId,
    handleSearch,
    handleTagClick,
    handleChapterClick,
    clearFilters,
  } = useBookTabFilters('/book/$bookId/highlights');
  const [selectedLabelColor, setSelectedLabelColor] = useState<string | undefined>(urlLabelColor);
  const [isReversed, setIsReversed] = useState(false);
  const [sidebarDrawerOpen, setSidebarDrawerOpen] = useState(false);

  const hasDateValues = !!dateFrom || !!dateTo;
  // A date range counts once, however many bounds it has.
  const activeFilterCount = [!!selectedLabelColor, !!selectedTagId, hasDateValues].filter(
    Boolean
  ).length;

  useResetOnChange([urlLabelColor], () => setSelectedLabelColor(urlLabelColor));

  useEffect(() => {
    const rawSearch = new URLSearchParams(locationSearch);
    const invalidFrom = rawSearch.has('from') && !parseDateSearchParam(rawSearch.get('from'));
    const invalidTo = rawSearch.has('to') && !parseDateSearchParam(rawSearch.get('to'));
    if (!invalidFrom && !invalidTo) return;

    navigate({
      search: (prev) => ({
        ...prev,
        from: invalidFrom ? undefined : prev.from,
        to: invalidTo ? undefined : prev.to,
      }),
      replace: true,
    });
  }, [locationSearch, navigate]);

  // Fetch available tags for the highlight dialog
  const { data: tagsResponse } = useGetTags(book.id);

  const handleLabelClick = useCallback(
    (newColor: string | null) => {
      setSelectedLabelColor(newColor || undefined);
      navigate({
        search: (prev) => ({ ...prev, labelColor: newColor || undefined }),
        replace: true,
      });
    },
    [navigate]
  );

  const handleDateRangeChange = useCallback(
    ({ from, to }: HighlightDateRange) => {
      navigate({
        search: (prev) => ({ ...prev, from, to }),
        replace: true,
      });
    },
    [navigate]
  );

  const handleBookmarkClick = useCallback(
    (highlightId: number) => {
      if (urlQueryText) {
        navigate({
          search: (prev) => ({ ...prev, queryText: undefined }),
          replace: true,
        });
      }
      scrollToElementWithHighlight(`highlight-${highlightId}`, { behavior: 'smooth' });
    },
    [navigate, urlQueryText]
  );

  const bookSearch = useBookSearch(book.id, queryText);

  const noteCountByHighlightId = useNoteCountsByHighlight();

  const bookmarksByHighlightId = useMemo(
    () => keyBy(book.bookmarks, 'highlight_id'),
    [book.bookmarks]
  );

  const chaptersInBookOrder: ChapterData[] = useMemo(() => {
    const toFilter = bookSearch.showSearchResults
      ? bookSearch.chapters
      : book.chapters.filter((chapter) => chapter.highlights.length > 0);

    const result = filterChaptersByHighlightDate(
      filterChaptersByLabel(selectedLabelColor, filterChaptersByTag(selectedTagId, toFilter)),
      { from: dateFrom, to: dateTo }
    ).map((chapter) => ({
      id: chapter.id,
      name: chapter.name || t('common.fallbacks.unknownChapter'),
      highlights: chapter.highlights,
    }));

    return result;
  }, [
    bookSearch.showSearchResults,
    bookSearch.chapters,
    book.chapters,
    selectedTagId,
    selectedLabelColor,
    dateFrom,
    dateTo,
    t,
  ]);

  const chapters: ChapterData[] = useMemo(
    () =>
      isReversed
        ? [...chaptersInBookOrder].reverse().map((chapter) => ({
            ...chapter,
            highlights: [...chapter.highlights].reverse(),
          }))
        : chaptersInBookOrder,
    [chaptersInBookOrder, isReversed]
  );

  const allHighlights = useMemo(() => {
    return chapters.flatMap((chapter) => chapter.highlights);
  }, [chapters]);

  const highlightsInBookOrder = useMemo(
    () => chaptersInBookOrder.flatMap((chapter) => chapter.highlights),
    [chaptersInBookOrder]
  );

  const highlightDialog = useHighlightDialog({ allHighlights, isMobile: !isDesktop });

  const tags = book.tags;

  const navData = useHighlightsPageData(chapters);

  const listFilterActive =
    bookSearch.showSearchResults || !!selectedTagId || !!selectedLabelColor || hasDateValues;
  const nothingYet = chapters.length === 0 && !listFilterActive;
  const emptyState = listFilterActive ? (
    <FilteredEmptyState
      message={t('highlights.page.filteredEmpty')}
      onClearFilters={() => {
        setSelectedLabelColor(undefined);
        clearFilters(['labelColor', 'from', 'to']);
      }}
    />
  ) : (
    <EmptyPage>{t('highlights.page.empty')}</EmptyPage>
  );

  const sidebarTabs = useHighlightsSidebarTabs({
    navChapters: navData.chapters,
    tags,
    tagGroups: book.tag_groups,
    bookId: book.id,
    bookmarks: book.bookmarks,
    allHighlights: highlightsInBookOrder,
    selectedTagId,
    selectedLabelColor,
    filterActive: listFilterActive,
    handleChapterClick,
    handleTagClick,
    handleLabelClick,
    handleBookmarkClick,
    setSidebarDrawerOpen,
  });

  return (
    <>
      {/* Desktop: portal left sidebar content */}
      {isDesktop &&
        leftSidebarEl &&
        createPortal(
          <HighlightsSidebar
            tags={tags}
            tagGroups={book.tag_groups}
            bookId={book.id}
            selectedTagId={selectedTagId}
            onTagClick={handleTagClick}
            selectedLabelColor={selectedLabelColor}
            onLabelClick={handleLabelClick}
            dateFrom={dateFrom}
            dateTo={dateTo}
            onDateRangeChange={handleDateRangeChange}
          />,
          leftSidebarEl
        )}

      <PageHeader
        title={BOOK_PAGE_LABELS.highlights}
        search={
          !nothingYet && (
            <SearchBar
              onSearch={handleSearch}
              placeholder={t('highlights.page.searchPlaceholder')}
              initialValue={queryText}
            />
          )
        }
        count={{ value: allHighlights.length, unit: 'highlights' }}
        sort={
          !nothingYet && (
            <SortToggle isReversed={isReversed} onToggle={() => setIsReversed(!isReversed)} />
          )
        }
      />

      {/* Content */}
      <HighlightsList
        chapters={chapters}
        bookmarksByHighlightId={bookmarksByHighlightId}
        noteCountByHighlightId={noteCountByHighlightId}
        isLoading={bookSearch.isSearching}
        emptyState={emptyState}
        onOpenHighlight={highlightDialog.open}
      />

      {isDesktop
        ? rightSidebarEl &&
          createPortal(
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <BookmarkList
                bookmarks={book.bookmarks}
                allHighlights={highlightsInBookOrder}
                onBookmarkClick={handleBookmarkClick}
                filterActive={listFilterActive}
              />
              <Divider />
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
                activeFilterCount={activeFilterCount}
                onClick={() => setSidebarDrawerOpen(true)}
              />,
              fabContainerEl
            )}

          <SidebarDrawer
            open={sidebarDrawerOpen}
            onClose={() => setSidebarDrawerOpen(false)}
            tabs={sidebarTabs}
            header={
              <HighlightDateFilter from={dateFrom} to={dateTo} onChange={handleDateRangeChange} />
            }
          />
        </>
      )}

      {/* Highlight dialog */}
      {highlightDialog.activeItem && (
        <HighlightViewDialog
          controller={highlightDialog}
          bookId={book.id}
          availableTags={tagsResponse?.items || []}
          bookmarksByHighlightId={bookmarksByHighlightId}
        />
      )}
    </>
  );
};

// --- Extracted subcomponents ---

interface HighlightsSidebarProps {
  tags: TagInBook[];
  tagGroups: TagGroupInBook[];
  bookId: number;
  selectedTagId: number | undefined;
  onTagClick: (tagId: number | null) => void;
  selectedLabelColor: string | undefined;
  onLabelClick: (color: string | null) => void;
  dateFrom: string | undefined;
  dateTo: string | undefined;
  onDateRangeChange: (range: HighlightDateRange) => void;
}

const HighlightsSidebar = ({
  tags,
  tagGroups,
  bookId,
  selectedTagId,
  onTagClick,
  selectedLabelColor,
  onLabelClick,
  dateFrom,
  dateTo,
  onDateRangeChange,
}: HighlightsSidebarProps) => (
  <>
    <Divider sx={{ mb: 4 }} />
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
      <HighlightDateFilter from={dateFrom} to={dateTo} onChange={onDateRangeChange} />
      <Divider />
      <TagsList
        tags={tags}
        tagGroups={tagGroups}
        bookId={bookId}
        selectedTag={selectedTagId}
        onTagClick={onTagClick}
      />
      <Divider sx={{ mt: 1 }} />
      <HighlightLabelsList
        bookId={bookId}
        selectedColor={selectedLabelColor}
        onLabelClick={onLabelClick}
      />
    </Box>
  </>
);

interface UseHighlightsSidebarTabsParams {
  navChapters: ChapterNavigationData[];
  tags: TagInBook[];
  tagGroups: TagGroupInBook[];
  bookId: number;
  bookmarks: Bookmark[];
  allHighlights: Highlight[];
  selectedTagId: number | undefined;
  selectedLabelColor: string | undefined;
  filterActive: boolean;
  handleChapterClick: (chapterId: number) => void;
  handleTagClick: (tagId: number | null) => void;
  handleLabelClick: (color: string | null) => void;
  handleBookmarkClick: (highlightId: number) => void;
  setSidebarDrawerOpen: (open: boolean) => void;
}

const useHighlightsSidebarTabs = ({
  navChapters,
  tags,
  tagGroups,
  bookId,
  bookmarks,
  allHighlights,
  selectedTagId,
  selectedLabelColor,
  filterActive,
  handleChapterClick,
  handleTagClick,
  handleLabelClick,
  handleBookmarkClick,
  setSidebarDrawerOpen,
}: UseHighlightsSidebarTabsParams): SidebarTab[] => {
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
          <Box>
            <TagsList
              tags={tags}
              tagGroups={tagGroups}
              bookId={bookId}
              selectedTag={selectedTagId}
              onTagClick={(id) => {
                handleTagClick(id);
                setSidebarDrawerOpen(false);
              }}
              hideTitle
            />
            <Box sx={{ mt: 3 }}>
              <HighlightLabelsList
                bookId={bookId}
                selectedColor={selectedLabelColor}
                onLabelClick={(id) => {
                  handleLabelClick(id);
                  setSidebarDrawerOpen(false);
                }}
              />
            </Box>
          </Box>
        ),
      },
      {
        label: t('common.entities.bookmarks'),
        content: (
          <BookmarkList
            bookmarks={bookmarks}
            allHighlights={allHighlights}
            filterActive={filterActive}
            onBookmarkClick={(id) => {
              handleBookmarkClick(id);
              setSidebarDrawerOpen(false);
            }}
            hideTitle
          />
        ),
      },
    ],
    [
      navChapters,
      handleChapterClick,
      tags,
      tagGroups,
      bookId,
      bookmarks,
      selectedTagId,
      handleTagClick,
      selectedLabelColor,
      filterActive,
      handleLabelClick,
      allHighlights,
      handleBookmarkClick,
      setSidebarDrawerOpen,
      t,
    ]
  );
};

// --- Private hooks and helpers ---

const useHighlightsPageData = (chapters: ChapterData[]) => {
  const navChapters: ChapterNavigationData[] = useMemo(() => {
    return chapters.map((chapter) => ({
      id: chapter.id,
      name: chapter.name,
      highlightCount: chapter.highlights.length,
      flashcardCount: sumBy(chapter.highlights, (h) => h.flashcards.length),
    }));
  }, [chapters]);

  return {
    chapters: navChapters,
  };
};

const useBookSearch = (bookId: number, searchText: string) => {
  const { data: searchResults, isLoading: isSearching } = useSearchBookHighlights(
    bookId,
    {
      searchText: searchText || 'placeholder',
    },
    {
      query: {
        enabled: searchText.length > 0,
      },
    }
  );

  const showSearchResults = searchText.length > 0;

  return {
    showSearchResults,
    chapters: searchResults?.chapters || [],
    isSearching: isSearching && showSearchResults,
  };
};

function filterChaptersByTag(
  selectedTagId: number | undefined,
  chaptersWithHighlights: ChapterWithHighlights[]
) {
  if (!selectedTagId) {
    return chaptersWithHighlights;
  }

  return chaptersWithHighlights
    .map((chapter) => ({
      ...chapter,
      highlights: chapter.highlights.filter((highlight) =>
        highlight.tags.some((tag) => tag.id === selectedTagId)
      ),
    }))
    .filter((chapter) => chapter.highlights.length > 0);
}

function filterChaptersByLabel(
  selectedLabelColor: string | undefined,
  chaptersWithHighlights: ChapterWithHighlights[]
) {
  if (!selectedLabelColor) {
    return chaptersWithHighlights;
  }

  return chaptersWithHighlights
    .map((chapter) => ({
      ...chapter,
      highlights: chapter.highlights.filter(
        (highlight) => highlight.label?.color === selectedLabelColor
      ),
    }))
    .filter((chapter) => chapter.highlights.length > 0);
}
