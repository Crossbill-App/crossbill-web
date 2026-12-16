import type { GetNotesForBookParams } from '@/api/generated/model';
import { useGetNotesForBook } from '@/api/generated/notes/notes.ts';
import { CardList } from '@/components/CardList.tsx';
import { Spinner } from '@/components/animations/Spinner.tsx';
import { EmptyPage } from '@/components/emptyPage/EmptyPage.tsx';
import { EmbeddingFeature } from '@/components/features/EmbeddingFeature.tsx';
import { PageHeader } from '@/components/layout/PageHeader.tsx';
import { GlobalSearchField } from '@/components/search/GlobalSearchField.tsx';
import { useGlobalSearch } from '@/components/search/useGlobalSearch.ts';
import { useBookPage } from '@/pages/BookPage/BookPageContext';
import { FilteredEmptyState } from '@/pages/BookPage/common/FilteredEmptyState.tsx';
import { useBookTabFilters } from '@/pages/BookPage/common/useBookTabFilters.ts';
import { AddIcon } from '@/theme/Icons.tsx';
import { Alert, Divider, IconButton } from '@mui/material';
import { useNavigate, useSearch } from '@tanstack/react-router';
import { useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';

import { BOOK_PAGE_LABELS } from '@/pages/BookPage/navigation/bookPageRoutes.ts';
import { SidebarFab } from '../common/SidebarFab.tsx';
import { SidebarDrawer, type SidebarTab } from '../navigation/SidebarDrawer.tsx';
import { TagsList } from '../navigation/TagsList/TagsList.tsx';
import { NoteCard } from './NoteCard';
import { NoteDialogs } from './NoteDialogs';
import { NoteKindFilter } from './components/NoteKindFilter';
import { useNoteDialogs } from './hooks/useNoteDialogs';
import {
  DEFAULT_NOTE_KINDS,
  type NoteKindValue,
  isDefaultKindSelection,
  noteKindOf,
} from './noteKinds';

export const NotesPage = () => {
  const { t } = useTranslation();
  const { book, isDesktop, leftSidebarEl, fabContainerEl } = useBookPage();
  const navigate = useNavigate({ from: '/book/$bookId/notes' });
  const { kinds, chapterId } = useSearch({ from: '/book/$bookId/notes' });

  const { queryText, handleSearch, selectedTagId, handleTagClick, clearFilters } =
    useBookTabFilters('/book/$bookId/notes');
  const [sidebarDrawerOpen, setSidebarDrawerOpen] = useState(false);

  const selectedKinds = kinds ?? DEFAULT_NOTE_KINDS;
  const kindFilterActive = kinds !== undefined;

  const params: GetNotesForBookParams = {
    chapter_id: chapterId,
    tag_id: selectedTagId,
  };
  const { data, isLoading, isError } = useGetNotesForBook(book.id, params);
  // NOTE: the orval axios mutator unwraps the response (`.then(({ data }) => data)`),
  // so the generated GET hook's `data` is the payload itself, not an AxiosResponse.
  const notes = data?.items ?? [];
  const visibleNotes = notes.filter((note) => selectedKinds.includes(noteKindOf(note.kind)));

  const search = useGlobalSearch({ queryText, bookId: book.id });
  const scoreByNoteId = new Map(
    search.results?.notes.map((match) => [match.id, match.score]) ?? []
  );

  // The search intersects with the kind and tag filters rather than replacing
  // them: a note must pass all of them. Matches are ordered best first.
  const notesToShow = search.results
    ? visibleNotes
        .filter((note) => scoreByNoteId.has(note.id))
        .sort((a, b) => (scoreByNoteId.get(b.id) ?? 0) - (scoreByNoteId.get(a.id) ?? 0))
    : visibleNotes;

  const filtersActive =
    search.hasQuery || kindFilterActive || !!selectedTagId || chapterId !== undefined;

  const nothingFound = !isLoading && !isError && notesToShow.length === 0;
  const nothingYet = nothingFound && !filtersActive;

  const noteDialogs = useNoteDialogs({ allNotes: notesToShow });

  const handleKindsChange = (next: NoteKindValue[]) => {
    void navigate({
      search: (prev) => ({
        ...prev,
        kinds: isDefaultKindSelection(next) ? undefined : next,
      }),
      replace: true,
    });
  };

  const sidebarTabs: SidebarTab[] = [
    {
      label: t('notes.shared.kinds'),
      content: <NoteKindFilter selected={selectedKinds} onChange={handleKindsChange} hideTitle />,
    },
    {
      label: t('common.entities.tags'),
      content: (
        <TagsList
          tags={book.tags}
          tagGroups={book.tag_groups}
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
  ];

  return (
    <>
      {isDesktop &&
        leftSidebarEl &&
        createPortal(
          <>
            <Divider sx={{ mb: 4 }} />
            <NoteKindFilter selected={selectedKinds} onChange={handleKindsChange} />
            <Divider sx={{ mb: 4 }} />
            <TagsList
              tags={book.tags}
              tagGroups={book.tag_groups}
              bookId={book.id}
              selectedTag={selectedTagId}
              onTagClick={handleTagClick}
              hideEmptyGroups
            />
          </>,
          leftSidebarEl
        )}

      <PageHeader
        title={BOOK_PAGE_LABELS.notes}
        search={
          !nothingYet && (
            <EmbeddingFeature>
              <GlobalSearchField
                value={queryText}
                onChange={handleSearch}
                placeholder={t('notes.notesPage.searchPlaceholder')}
              />
            </EmbeddingFeature>
          )
        }
        count={{ value: notesToShow.length, unit: 'notes' }}
        action={
          <IconButton
            aria-label={t('notes.shared.addNote')}
            color="primary"
            onClick={noteDialogs.openCreate}
          >
            <AddIcon />
          </IconButton>
        }
      />

      {search.isError && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          {t('notes.notesPage.searchFailed')}
        </Alert>
      )}

      {isLoading && <Spinner />}
      {isError && <Alert severity="error">{t('notes.notesPage.loadFailed')}</Alert>}
      {nothingFound &&
        (filtersActive ? (
          <FilteredEmptyState
            message={t('notes.notesPage.filteredEmpty')}
            onClearFilters={() => clearFilters(['kinds', 'chapterId'])}
          />
        ) : (
          <EmptyPage>{t('notes.notesPage.empty')}</EmptyPage>
        ))}

      <CardList>
        {notesToShow.map((note) => (
          <li key={note.id}>
            <NoteCard note={note} onClick={() => noteDialogs.openView(note)} />
          </li>
        ))}
      </CardList>

      {!isDesktop &&
        fabContainerEl &&
        createPortal(
          <SidebarFab
            activeFilterCount={[!!selectedTagId, kindFilterActive].filter(Boolean).length}
            onClick={() => setSidebarDrawerOpen(true)}
          />,
          fabContainerEl
        )}
      {!isDesktop && (
        <SidebarDrawer
          open={sidebarDrawerOpen}
          onClose={() => setSidebarDrawerOpen(false)}
          tabs={sidebarTabs}
        />
      )}

      <NoteDialogs controller={noteDialogs} />
    </>
  );
};
