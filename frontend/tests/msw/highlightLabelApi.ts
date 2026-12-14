import type { BookDetails, HighlightLabel, HighlightLabelInBook } from '@/api/generated/model';
import { http, HttpResponse } from 'msw';
import { aBookDetails, aChapter, aHighlight, KOREADER_COLOR_CODE } from '../fixtures/book';
import { bookApi } from './bookApi';
import { worker } from './worker';

interface Recorded {
  url: string;
  body: unknown;
}

export interface HighlightLabelApi {
  /** Every request that moved one highlight to another colour, in order. */
  colourChanges: Recorded[];
  /** Every request that named a colour or cleared its name, in order; a clear has no body. */
  relabels: Recorded[];
}

/** A book of one highlight, for a test that cares only about the labels beside it. */
const aBookOfOneHighlight = (): BookDetails =>
  aBookDetails({
    chapters: [
      aChapter({ id: 10, highlights: [aHighlight({ id: 300, text: 'The lantern went out' })] }),
    ],
  });

/** The book with one highlight now wearing another label, as a change of Colour leaves it. */
const withLabel = (book: BookDetails, highlightId: number, label: HighlightLabel): BookDetails => ({
  ...book,
  chapters: book.chapters.map((chapter) => ({
    ...chapter,
    highlights: chapter.highlights.map((highlight) =>
      highlight.id === highlightId ? { ...highlight, label } : highlight
    ),
  })),
});

/**
 * Serves a book and its labels, and records what each edit asks for.
 *
 * The two edits are told apart by which endpoint they reach, which is the whole
 * point of the split: `.../highlights/:id/color` moves one highlight, where
 * `.../highlight-labels/:color` writes the label every highlight of that colour
 * shares. A test asserting "only this highlight moved" reads it off `colourChanges`
 * being the only list with anything in it.
 *
 * A change of Colour really does move the highlight here, so the book served afterwards
 * reports the label of the colour it landed in. That is what makes the swap
 * from an unnamed colour's dot to a named one's chip observable at all, and a
 * popover anchored to the old element is what put it in the screen's corner.
 *
 * Naming or clearing a colour round-trips the same way: the next list of labels
 * serves the name the edit left, so a cleared colour is back on its global label.
 *
 * Installs the handlers itself, ahead of `bookApi`'s defaults, because the
 * first matching handler wins and `bookApi` serves an empty label list.
 */
export function highlightLabelApi(
  labels: HighlightLabelInBook[],
  book: BookDetails = aBookOfOneHighlight()
): HighlightLabelApi {
  const colourChanges: Recorded[] = [];
  const relabels: Recorded[] = [];
  let served = book;
  let servedLabels = labels;

  const relabel = (color: unknown, label: string | null) => {
    servedLabels = servedLabels.map((entry) =>
      entry.color === color ? { ...entry, label } : entry
    );
  };

  const record = async (into: Recorded[], request: Request) => {
    const body = request.method === 'DELETE' ? null : await request.json();
    into.push({ url: new URL(request.url).pathname, body });
    return body as Record<string, string>;
  };

  const handlers = [
    http.get('/api/v1/books/:bookId', () => HttpResponse.json(served)),
    http.get('/api/v1/books/:bookId/highlight-labels', () =>
      HttpResponse.json({ items: servedLabels })
    ),
    http.patch(
      '/api/v1/books/:bookId/highlights/:highlightId/color',
      async ({ params, request }) => {
        const body = await record(colourChanges, request);
        const landed = servedLabels.find((label) => label.color === body.color);
        const moved: HighlightLabel = {
          color: body.color,
          text: landed?.label ?? null,
          color_code: landed?.color_code ?? KOREADER_COLOR_CODE.red,
        };
        served = withLabel(served, Number(params.highlightId), moved);
        return HttpResponse.json(moved);
      }
    ),
    http.put('/api/v1/books/:bookId/highlight-labels/:color', async ({ params, request }) => {
      const body = await record(relabels, request);
      relabel(params.color, body.label);
      return HttpResponse.json({ color: params.color, label: body.label });
    }),
    http.delete('/api/v1/books/:bookId/highlight-labels/:color', async ({ params, request }) => {
      await record(relabels, request);
      relabel(params.color, null);
      return new HttpResponse(null, { status: 204 });
    }),
  ];

  worker.use(...handlers, ...bookApi({ book }).handlers);

  return { colourChanges, relabels };
}
