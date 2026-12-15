import type {
  BookDetails,
  Bookmark,
  BookWithHighlightCount,
  ChapterInBook,
  Flashcard,
  Highlight,
  HighlightLabelInBook,
} from '@/api/generated/model';

/** The colour codes the server draws KOReader's colours in. */
export const KOREADER_COLOR_CODE = {
  yellow: '#F59E0B',
  red: '#EF4444',
} as const;

/** One colour the book's highlights are drawn in, as `GET /books/:id/highlight-labels` lists it. */
export const aHighlightLabel = (
  overrides: Partial<HighlightLabelInBook> = {}
): HighlightLabelInBook => ({
  color: 'yellow',
  color_code: KOREADER_COLOR_CODE.yellow,
  label: null,
  global_label: null,
  highlight_count: 2,
  ...overrides,
});

export const aHighlight = (overrides: Partial<Highlight> = {}): Highlight => ({
  id: 300,
  book_id: 1,
  chapter_id: 10,
  chapter: 'Chapter One',
  chapter_number: 1,
  text: 'The map is not the territory.',
  datetime: '2026-01-01T00:00:00',
  tags: [],
  flashcards: [],
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  ...overrides,
});

export const aBookmark = (overrides: Partial<Bookmark> = {}): Bookmark => ({
  id: 900,
  book_id: 1,
  highlight_id: 300,
  created_at: '2026-07-06T00:00:00Z',
  ...overrides,
});

export const aFlashcard = (overrides: Partial<Flashcard> = {}): Flashcard => ({
  id: 700,
  user_id: 1,
  book_id: 1,
  highlight_id: null,
  chapter_id: null,
  note_id: null,
  question: 'What is attention?',
  answer: 'A filter.',
  status: 'active',
  origin: 'manual',
  due: null,
  last_review: null,
  ...overrides,
});

export const aChapter = (overrides: Partial<ChapterInBook> = {}): ChapterInBook => ({
  id: 10,
  name: 'Chapter One',
  chapter_number: 1,
  parent_id: null,
  start_offset: 0,
  read_state: 'not_read',
  highlights: [],
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  ...overrides,
});

/**
 * Highlights sitting in no chapter are absent from the tree but present in
 * `highlight_count`, so a test that needs them sets the count explicitly.
 */
export const aBookDetails = (overrides: Partial<BookDetails> = {}): BookDetails => {
  const book = {
    id: 1,
    title: 'The Pragmatic Reader',
    authors: 'Ada Lovelace',
    isbn: null,
    cover_file: null,
    cover_blurhash: null,
    description: null,
    language: 'en',
    page_count: 320,
    review_at_session_start: false,
    tags: [],
    tag_groups: [],
    bookmarks: [],
    book_flashcards: [],
    chapters: [aChapter()],
    latest_reading_offset: null,
    progress_percent: null,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    last_viewed: null,
    ...overrides,
  };
  return {
    ...book,
    highlight_count:
      overrides.highlight_count ??
      book.chapters.reduce((sum, chapter) => sum + chapter.highlights.length, 0),
  };
};

export const aBookCard = (
  overrides: Partial<BookWithHighlightCount> = {}
): BookWithHighlightCount => ({
  id: 1,
  title: 'The Pragmatic Reader',
  authors: 'Ada Lovelace',
  isbn: null,
  cover_file: null,
  cover_blurhash: null,
  highlight_count: 0,
  flashcard_count: 0,
  note_count: 0,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  ...overrides,
});
