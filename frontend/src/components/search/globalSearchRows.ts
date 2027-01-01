import type {
  BookSearchMatch,
  DigestSearchMatch,
  GlobalSearchResults,
  HighlightSearchMatch,
  NoteSearchMatch,
  RankedContentGroups,
} from '@/api/generated/model';
import { linkOptions } from '@tanstack/react-router';

type GlobalSearchRowType = 'highlight' | 'note' | 'chapterDigest' | 'book';

export interface GlobalSearchRow {
  key: string;
  type: GlobalSearchRowType;
  /** Cosine similarity, or null for a book: a name match is not a ranking. */
  score: number | null;
  id: number;
  bookId: number;
  title: string | null;
  text: string;
  bookTitle: string;
  chapterLabel: string | null;
  coverFile: string | null;
  coverBlurhash: string | null;
}

/** A row the endpoint scored, and so one the merged ranking can order. */
type RankedSearchRow = GlobalSearchRow & { score: number };

export const MAX_GLOBAL_SEARCH_ROWS = 10;

/** What a row's type is called wherever one is labelled to the reader, as translation keys. */
export const SEARCH_ROW_TYPE_LABEL_KEYS = {
  highlight: 'common.entities.highlight',
  note: 'common.entities.note',
  chapterDigest: 'search.rowTypes.chapterDigest',
  book: 'search.rowTypes.book',
} as const satisfies Record<GlobalSearchRowType, string>;

const highlightRows = (matches: HighlightSearchMatch[]): RankedSearchRow[] =>
  matches.map((match) => ({
    key: `highlight-${match.id}`,
    type: 'highlight',
    score: match.score,
    id: match.id,
    bookId: match.book_id,
    title: null,
    text: match.text,
    bookTitle: match.book_title,
    chapterLabel: match.chapter_name,
    coverFile: match.cover_file,
    coverBlurhash: match.cover_blurhash,
  }));

/**
 * Notes with no linked book are dropped: their row would have no cover and no
 * page to open, since a note view only exists inside a book. They stay
 * invisible until a global note view exists.
 */
const noteRows = (matches: NoteSearchMatch[]): RankedSearchRow[] =>
  matches.flatMap((match) => {
    // `books[0]` is untyped as optional (noUncheckedIndexedAccess is off), so
    // the emptiness check is on `.length`, not on `book` itself.
    if (match.books.length === 0) return [];
    const book = match.books[0];
    return [
      {
        key: `note-${match.id}`,
        type: 'note' as const,
        score: match.score,
        id: match.id,
        bookId: book.id,
        title: match.title,
        text: match.body,
        bookTitle: book.title,
        chapterLabel: null,
        coverFile: book.cover_file,
        coverBlurhash: book.cover_blurhash,
      },
    ];
  });

/** A digest's row opens the chapter it summarises, not the digest itself. */
const digestRows = (matches: DigestSearchMatch[]): RankedSearchRow[] =>
  matches.map((match) => ({
    key: `digest-${match.id}`,
    type: 'chapterDigest',
    score: match.score,
    id: match.chapter_id,
    bookId: match.book_id,
    title: null,
    text: match.summary,
    bookTitle: match.book_title,
    chapterLabel: match.chapter_name,
    coverFile: match.cover_file,
    coverBlurhash: match.cover_blurhash,
  }));

/** The author rides on `chapterLabel`, the field the metadata line renders. */
const bookRows = (matches: BookSearchMatch[]): GlobalSearchRow[] =>
  matches.map((match) => ({
    key: `book-${match.id}`,
    type: 'book',
    score: null,
    id: match.id,
    bookId: match.id,
    title: match.title,
    text: '',
    bookTitle: match.title,
    chapterLabel: match.authors,
    coverFile: match.cover_file,
    coverBlurhash: match.cover_blurhash,
  }));

/**
 * Flattens the endpoint's three scored groups into one list ranked by score.
 *
 * Scores are cosine similarity on one scale for all three types, which is what
 * makes a merged ranking meaningful rather than a presentation trick. Both
 * readers of the endpoint show one list: three lists side by side make the
 * reader compare scores the ranking has already compared.
 */
export const mergeSearchRows = (results: RankedContentGroups | undefined): GlobalSearchRow[] => {
  if (!results) return [];

  return [
    ...highlightRows(results.highlights),
    ...noteRows(results.notes),
    ...digestRows(results.digests),
  ].sort((a, b) => b.score - a.score);
};

/** Books on top, capped by the endpoint rather than here; then the ranking cut to fit. */
export const toGlobalSearchRows = (results: GlobalSearchResults | undefined): GlobalSearchRow[] =>
  results
    ? [...bookRows(results.books), ...mergeSearchRows(results).slice(0, MAX_GLOBAL_SEARCH_ROWS)]
    : [];

/**
 * The DOM id a row's element carries. Shared by the row itself and by
 * `aria-activedescendant` on the listbox, so the two cannot drift apart.
 */
export const globalSearchRowDomId = (row: GlobalSearchRow) => `global-search-${row.key}`;

/**
 * Router props for a row, as a switch rather than strings on the row itself:
 * TanStack Router types `to` against the route tree, and a `to: string` field
 * would throw that away.
 *
 * Lives beside `GlobalSearchRow` rather than in the row component: it is a
 * pure function of the row, and both `GlobalSearchResultRow` (click) and
 * `GlobalSearch` (Enter) need it, so it can't be component-local without
 * either duplicating it or exporting it from a component file — the latter
 * trips `react-refresh/only-export-components`.
 */
export const rowLinkProps = (row: Pick<GlobalSearchRow, 'type' | 'bookId' | 'id'>) => {
  const params = { bookId: String(row.bookId) };
  switch (row.type) {
    case 'highlight':
      return linkOptions({
        to: '/book/$bookId/highlights',
        params,
        search: { highlightId: row.id },
      });
    case 'note':
      return linkOptions({ to: '/book/$bookId/notes', params, search: { noteId: row.id } });
    case 'chapterDigest':
      return linkOptions({
        to: '/book/$bookId/structure',
        params,
        search: { chapterId: row.id },
      });
    // The book's landing page: `/book/$bookId` only redirects here.
    case 'book':
      return linkOptions({ to: '/book/$bookId/structure', params });
  }
};
