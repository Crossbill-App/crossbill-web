import type {
  CreatedHighlightResponse,
  HighlightLocatorResponse,
  PageViewPush,
  PositionList,
  RangeLocatorResponse,
  ReadingPositionResponse,
  SelectionHighlightCreate,
  WebPublicationManifest,
} from '@/api/generated/model';
import { delay, http, HttpResponse } from 'msw';
import {
  aHighlightLocator,
  aManifest,
  aPositionList,
  noReadingPosition,
} from '../fixtures/publication';
import { aHold } from './hold';

const MANIFEST_PATH = '/api/v1/readium/books/:bookId/manifest.json';
const POSITIONS_PATH = '/api/v1/readium/books/:bookId/positions.json';
const READIUM_SESSION_PATH = '/api/v1/readium/books/:bookId/session';
const RESOURCE_PATH = '/api/v1/readium/books/:bookId/resources/*';
const POSITION_PATH = '/api/v1/readium/books/:bookId/reading-position';
const RANGE_LOCATOR_PATH = '/api/v1/readium/books/:bookId/range-locator';
const PAGE_VIEWS_PATH = '/api/v1/readium/books/:bookId/page-views';
const HIGHLIGHT_LOCATORS_PATH = '/api/v1/books/:bookId/highlight-locators';
const HIGHLIGHT_LOCATOR_PATH = '/api/v1/highlights/:highlightId/locator';
const HIGHLIGHTS_PATH = '/api/v1/books/:bookId/highlights';

/** An anchor half-way through chapter two, for a contents entry to start a subchapter at. */
export const CHAPTER_TWO_SECOND_HALF = 'second-half';

const PARAGRAPH = 'Attention is the rarest and purest form of generosity.';

/** A chapter as an EPUB actually ships one: XHTML, with its own namespace. */
const chapterDocument = (title: string, paragraphs = 1, anchorAt?: number) =>
  `<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
  <head><title>${title}</title></head>
  <body><h1>${title}</h1>${Array.from(
    { length: paragraphs },
    (_, index) =>
      `<p${index === anchorAt ? ` id="${CHAPTER_TWO_SECOND_HALF}"` : ''}>${PARAGRAPH}</p>`
  ).join('')}</body>
</html>`;

/**
 * A chapter that tries to break out of its frame, by every route a document has.
 *
 * The `onerror` image is a `data:` URL because a missing file's request outlives
 * the test that provoked it.
 */
const hostileChapter = () =>
  `<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
  <head>
    <title>On Attention</title>
    <script>parent.document.body.setAttribute('data-pwned', 'inline-script')</script>
    <script src="evil.js"></script>
    <meta http-equiv="REFRESH" content="0; url=escape-hatch.xhtml" />
  </head>
  <body onload="parent.document.body.setAttribute('data-pwned', 'onload')">
    <h1>On Attention</h1>
    <p><a href="javascript:parent.document.body.setAttribute('data-pwned','href')">A link.</a></p>
    <img src="data:image/png;base64,bm90LWFuLWltYWdl" onerror="parent.document.body.setAttribute('data-pwned', 'onerror')" />
  </body>
</html>`;

/**
 * A chapter whose DOCTYPE, once serialised, closes early: the markup inside its
 * system identifier becomes the document, and the real one a trailing comment.
 */
const doctypeBreakoutChapter = () =>
  `<!DOCTYPE html SYSTEM 'x"><html xmlns="http://www.w3.org/1999/xhtml"><head><title>a</title><script>parent.document.body.setAttribute("data-pwned", "doctype")</script></head><body><h1>On Attention</h1></body></html><?x '>
<html xmlns="http://www.w3.org/1999/xhtml">
  <head><title>On Attention</title></head>
  <body><h1>On Attention</h1></body>
</html><?y ?>`;

/** A chapter whose nested frame comes before the head a policy would go in. */
const lateHeadChapter = () =>
  `<html xmlns="http://www.w3.org/1999/xhtml">
  <body>
    <h1>On Attention</h1>
    <iframe srcdoc="&lt;script>parent.parent.document.body.setAttribute('data-pwned', 'srcdoc')&lt;/script>"></iframe>
  </body>
  <head><title>On Attention</title></head>
</html>`;

const HOSTILE_CHAPTERS = {
  scripts: hostileChapter,
  'doctype breakout': doctypeBreakoutChapter,
  'late head': lateHeadChapter,
};

/** The names of the two links in the first chapter `readiumApi({ withLinks: true })` serves. */
export const LINK_INTO_THE_BOOK = 'the second half';
export const LINK_OUT_OF_THE_BOOK = 'the web';

/** A first chapter that links to the middle of the second, and to a page outside the book. */
const linkingChapter = () =>
  `<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
  <head><title>On Attention</title></head>
  <body>
    <h1>On Attention</h1>
    <p>${PARAGRAPH}</p>
    <p>See <a href="chapter2.xhtml#${CHAPTER_TWO_SECOND_HALF}"><em>${LINK_INTO_THE_BOOK}</em></a>, or <a href="https://example.com/">${LINK_OUT_OF_THE_BOOK}</a>.</p>
  </body>
</html>`;

/** A first chapter of several pages whose every word is different: `word1`, `word2` and on. */
const countingChapter = () => {
  const paragraphs = Array.from({ length: 60 }, (_, paragraph) =>
    Array.from({ length: 40 }, (_, word) => `word${paragraph * 40 + word + 1}`).join(' ')
  );
  return `<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
  <head><title>On Counting</title></head>
  <body>
    <h1>On Counting</h1>
    ${paragraphs.map((text) => `<p>${text}</p>`).join('\n    ')}
  </body>
</html>`;
};

/** A first chapter that is a picture and no text. */
const pictureChapter = () =>
  `<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
  <head><title>Plate</title></head>
  <body><img alt="" width="300" height="300" src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'/%3E" /></body>
</html>`;

/** The files `aManifest` names, keyed by the path the resource route receives. */
const RESOURCES: Record<string, { body: string; type: string } | undefined> = {
  'OEBPS/chapter1.xhtml': { body: chapterDocument('On Attention'), type: 'application/xhtml+xml' },
  // Long enough to paginate into many columns, so a test can open the book
  // part-way through a chapter rather than only at the head of one. Safe for
  // every other test because nothing here turns more than one page into it.
  'OEBPS/chapter2.xhtml': {
    body: chapterDocument('On Memory', 240, 120),
    type: 'application/xhtml+xml',
  },
  'OEBPS/style.css': { body: 'body { margin: 0; }', type: 'text/css' },
  'OEBPS/evil.js': {
    body: "parent.document.body.setAttribute('data-pwned', 'external-script')",
    type: 'text/javascript',
  },
};

/**
 * Where the reader resumes from, and every Page View Push.
 *
 * The reader pushes debounced and again on the way out, so a test asserts on
 * `pushes` rather than on a spy: what matters is what reached the server.
 * Register these after `readiumApi()`, which MSW resolves newest first.
 */
export const readingPositionAndPageViewsApi = (
  readingPosition: ReadingPositionResponse = noReadingPosition()
) => {
  const pushes: PageViewPush[] = [];
  const handlers = [
    http.get(POSITION_PATH, () => HttpResponse.json(readingPosition)),
    http.post(PAGE_VIEWS_PATH, async ({ request }) => {
      pushes.push((await request.json()) as PageViewPush);
      return new HttpResponse(null, { status: 204 });
    }),
  ];
  return { handlers, pushes };
};

/**
 * Where the book's highlights are in its EPUB. Register these after `readiumApi()`,
 * which MSW resolves newest first.
 */
export const highlightLocatorsApi = (
  items: HighlightLocatorResponse[] = [],
  { until, onRequest }: { until?: Promise<void>; onRequest?: () => void } = {}
) => [
  http.get(HIGHLIGHT_LOCATORS_PATH, async () => {
    onRequest?.();
    await until;
    return HttpResponse.json({ items });
  }),
];

/**
 * Where each of these highlights is, one at a time; any other id 404s, as a deleted
 * highlight does. Register these after `readiumApi()`, which MSW resolves newest first.
 */
export const highlightLocatorApi = (
  items: HighlightLocatorResponse[],
  { delayMs, onRequest }: { delayMs?: number; onRequest?: () => void } = {}
) => [
  http.get(HIGHLIGHT_LOCATOR_PATH, async ({ params }) => {
    onRequest?.();
    const highlightId = Number(params.highlightId);
    if (delayMs) await delay(delayMs);
    const item = items.find((candidate) => candidate.highlight_id === highlightId);
    return item ? HttpResponse.json(item) : new HttpResponse(null, { status: 404 });
  }),
];

/**
 * Where a range given as two xpoints is; `null` 404s, as xpoints that name no place in the
 * book do. Register these after `readiumApi()`, which MSW resolves newest first.
 */
export const rangeLocatorApi = (answer: RangeLocatorResponse | null) => {
  const asked: Record<string, string>[] = [];
  const handlers = [
    http.get(RANGE_LOCATOR_PATH, ({ request }) => {
      asked.push(Object.fromEntries(new URL(request.url).searchParams));
      return answer ? HttpResponse.json(answer) : new HttpResponse(null, { status: 404 });
    }),
  ];
  return { handlers, asked };
};

export interface HighlightCreationAnswer {
  status?: number;
  id?: number;
  delayMs?: number;
  /** Held until this settles, for a test that says when the server answers. */
  until?: Promise<void>;
}

/**
 * A 201 carries the new highlight's Locator; a 200, for a passage already stored, does
 * not. Register these after `readiumApi()`, which MSW resolves newest first.
 */
export const highlightCreationApi = (
  answers: HighlightCreationAnswer[],
  { onCreated }: { onCreated?: (id: number) => void } = {}
) => {
  const bodies: SelectionHighlightCreate[] = [];
  const handlers = [
    http.post(HIGHLIGHTS_PATH, async ({ request, params }) => {
      const body = (await request.json()) as SelectionHighlightCreate;
      const {
        status = 201,
        id = 400,
        delayMs,
        until,
      } = answers[Math.min(bodies.length, answers.length - 1)];
      bodies.push(body);
      if (delayMs) await delay(delayMs);
      await until;
      if (status >= 400) return new HttpResponse(null, { status });
      onCreated?.(id);
      return HttpResponse.json(
        {
          id,
          book_id: Number(params.bookId),
          text: body.locator.text?.highlight ?? '',
          color: body.color ?? 'gray',
          start_xpoint: '/body/DocFragment[1]/body/p[1]/text().0',
          end_xpoint: '/body/DocFragment[1]/body/p[1]/text().10',
          datetime: '2026-09-15 12:00:00',
          locator: status === 201 ? aHighlightLocator(id).locator : null,
        } satisfies CreatedHighlightResponse,
        { status }
      );
    }),
  ];
  return { handlers, bodies };
};

interface ReadiumApiOptions {
  manifest?: WebPublicationManifest;
  positions?: PositionList;
  /** Seconds of life the Readium session endpoint claims for the publication cookie. */
  expiresIn?: number;
  /** Serve the first chapter as a book that attacks the page that opened it. */
  hostile?: keyof typeof HOSTILE_CHAPTERS;
  /** The `Content-Type` a first chapter these options replace is served under. */
  firstChapterContentType?: string;
  /** Serve the first chapter with a link into the second and one out of the book. */
  withLinks?: boolean;
  /** Serve the first chapter as pages of words each different from the rest. */
  counting?: boolean;
  /** Serve the first chapter as a picture with no text. */
  picture?: boolean;
  /** Told about every request these handlers answer, for tests about what was sent. */
  onRequest?: (request: Request) => void;
}

/**
 * The web reader's endpoints for a book that has an EPUB — resources included.
 *
 * The navigator fetches the reading order itself, so serving the chapters here
 * is what lets a test drive the real thing rather than a mock of it.
 */
export const readiumApi = ({
  manifest,
  positions,
  expiresIn = 900,
  hostile,
  firstChapterContentType = 'application/xhtml+xml',
  withLinks = false,
  counting = false,
  picture = false,
  onRequest = () => {},
}: ReadiumApiOptions = {}) => [
  http.post(READIUM_SESSION_PATH, ({ request }) => {
    onRequest(request);
    return HttpResponse.json({ expires_in: expiresIn });
  }),
  http.get(MANIFEST_PATH, ({ request }) => {
    onRequest(request);
    return HttpResponse.json(manifest ?? aManifest());
  }),
  http.get(POSITIONS_PATH, ({ request }) => {
    onRequest(request);
    return HttpResponse.json(positions ?? aPositionList());
  }),
  // An open reader asks where to resume and sends the Page Views it shows, so
  // every test that opens one meets these whether or not it is about them.
  // `readingPositionAndPageViewsApi` is the version with a place to resume from and a
  // memory of what was pushed.
  ...readingPositionAndPageViewsApi().handlers,
  // And it asks where the book's highlights are, whether or not the test is about
  // them; `highlightLocatorsApi` with items is the version that has some.
  ...highlightLocatorsApi(),
  // A link into the reader at a highlight asks where that one is; unanswered, it opens at the start.
  ...highlightLocatorApi([]),
  http.get(RESOURCE_PATH, ({ request, params }) => {
    onRequest(request);
    const path = String(params[0]);
    const firstChapter = [
      hostile && HOSTILE_CHAPTERS[hostile](),
      withLinks && linkingChapter(),
      counting && countingChapter(),
      picture && pictureChapter(),
    ].find(Boolean);
    const rewritten =
      firstChapter && path === 'OEBPS/chapter1.xhtml'
        ? { body: firstChapter, type: firstChapterContentType }
        : undefined;
    const resource = rewritten ?? RESOURCES[path];
    if (!resource) return new HttpResponse(null, { status: 404 });
    return new HttpResponse(resource.body, {
      headers: { 'Content-Type': resource.type, ETag: `"${path}"` },
    });
  }),
];

/** A Readium session endpoint that answers only once the test releases it. */
export const aHeldReadiumSession = () => {
  const { released, release } = aHold();
  const handler = http.post(READIUM_SESSION_PATH, async () => {
    await released;
    return HttpResponse.json({ expires_in: 900 });
  });
  return { handler, release };
};

/** The first chapter, served only once the test releases it. Register after `readiumApi()`. */
export const aHeldFirstChapter = () => {
  const { released, release } = aHold();
  let isRequested = false;
  // Answering nothing passes the request on to the handler that serves it.
  const handler = http.get(RESOURCE_PATH, async ({ params }) => {
    if (String(params[0]) !== 'OEBPS/chapter1.xhtml') return;
    isRequested = true;
    await released;
  });
  return { handler, release, isRequested: () => isRequested };
};
