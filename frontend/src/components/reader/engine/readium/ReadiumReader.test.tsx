import {
  PublicationUnavailableError,
  type EbookAppearance,
  type EbookDecoration,
  type EbookLocator,
  type EbookPageText,
  type EbookSelection,
  type PageTurnDirection,
} from '@/components/reader/engine/EbookReader.ts';
import { ReadiumReader } from '@/components/reader/engine/readium/ReadiumReader.ts';
import { fontSizeRangeConfig } from '@readium/navigator';
import { aDetailedPositionList, aManifest, aPositionList } from '@tests/fixtures/publication';
import { fakeTheClock } from '@tests/harness/fakeClock';
import { drawnOn, drawnRanges } from '@tests/harness/paintedHighlights';
import { afterFrames } from '@tests/harness/settle';
import {
  adjustSelectionInBook as adjustSelectionIn,
  endOf,
  paragraphsOnThePage,
  rangeOver,
  selectInBook as selectIn,
  startOf,
  tapAt,
  visibleFrame as visibleFrameIn,
} from '@tests/harness/textSelection';
import {
  CHAPTER_TWO_SECOND_HALF,
  LINK_INTO_THE_BOOK,
  LINK_OUT_OF_THE_BOOK,
  readiumApi,
} from '@tests/msw/readiumApi';
import { worker } from '@tests/msw/worker';
import { last } from 'lodash';
import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { userEvent } from 'vitest/browser';

const MANIFEST_PATH = '/api/v1/readium/books/:bookId/manifest.json';
const MANIFEST_URL = `${window.location.origin}/api/v1/readium/books/1/manifest.json`;

/** The reader's defaults as the seam carries them: the light page, at the book's own size. */
const AN_APPEARANCE: EbookAppearance = {
  fontSize: 1,
  typeface: null,
  lineHeight: null,
  paragraphSpacing: null,
  paragraphIndent: null,
  textAlign: null,
  hyphens: null,
  columnCount: 1,
  pageBackgroundColor: '#fafaf9',
  pageTextColor: '#1c1917',
};

let host: HTMLDivElement;
let reader: ReadiumReader;

const recordEvents = () => {
  const positions: (number | undefined)[] = [];
  const turns: PageTurnDirection[] = [];
  const tocHrefs: (string | null)[] = [];
  const selections: (EbookSelection | null)[] = [];
  const pagesLeft: (number | null)[] = [];
  reader.onLocatorChanged((locator) => positions.push(locator.locations.position));
  reader.onPageTurnRequested((direction) => turns.push(direction));
  reader.onTocEntryChanged((href) => tocHrefs.push(href));
  reader.onSelectionChanged((selection) => selections.push(selection));
  reader.onPagesLeftInChapterChanged((pages) => pagesLeft.push(pages));
  return {
    positions,
    turns,
    tocHrefs,
    selections,
    pagesLeft,
    clear: () => {
      positions.length = 0;
      turns.length = 0;
      tocHrefs.length = 0;
      selections.length = 0;
      pagesLeft.length = 0;
    },
  };
};

/** The book on the reader's own defaults, which is what every test but the appearance ones needs. */
const openTheBook = (signal?: AbortSignal) =>
  reader.open(MANIFEST_URL, { appearance: AN_APPEARANCE, signal });

/** The book opened at a place, the way a resume hands one over. */
const openTheBookAt = (initialLocator: EbookLocator) =>
  reader.open(MANIFEST_URL, { appearance: AN_APPEARANCE, initialLocator });

/** A place in the book's second chapter, which `aDetailedPositionList` splits in three. */
const inChapterTwo = (locations: EbookLocator['locations']): EbookLocator => ({
  href: 'resources/OEBPS/chapter2.xhtml',
  type: 'application/xhtml+xml',
  locations,
});

const CHAPTER_TWO = 'resources/OEBPS/chapter2.xhtml';

/** A highlight over a word the first chapter uses twice: in its heading, and in its text. */
const A_HIGHLIGHT: EbookDecoration = {
  id: 'highlight-7',
  locator: {
    href: 'resources/OEBPS/chapter1.xhtml',
    type: 'application/xhtml+xml',
    locations: { cssSelector: 'p' },
    text: { highlight: 'Attention' },
  },
  colorCode: '#f59e0b',
  opacity: 0.35,
  style: 'wash',
};

const frame = () => host.querySelector('iframe');

/** Where in the frame a reader would put their finger to hit that range. */
const centreOf = (range: Range) => {
  const rect = range.getClientRects()[0];
  return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 };
};

const visibleFrame = () => visibleFrameIn(host);

const visibleFrameText = () => visibleFrame()?.contentDocument?.body.textContent ?? '';

const adjustSelectionInBook = (phrase: string) => adjustSelectionIn(host, phrase);

const selectInBook = (phrase: string, occurrence = 1) => selectIn(host, phrase, occurrence);

/** How long the engine gives a changing selection to settle before reporting it. */
const SELECTION_SETTLE_MS = 200;

/** The clock moved past the settle, so whatever it was going to report is in. */
const afterTheSelectionSettles = () => vi.advanceTimersByTimeAsync(SELECTION_SETTLE_MS);

/** The same gesture over nothing, which is what dropping a selection is. */
const tapTheBook = () => {
  const chapter = visibleFrame()!.contentDocument!;
  chapter.getSelection()?.removeAllRanges();
  chapter.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
};

/** What ReadiumCSS has written into the chapter for one of its user settings. */
const userProperty = (name: string) =>
  visibleFrame()?.contentDocument?.documentElement.style.getPropertyValue(`--USER__${name}`) ?? '';

beforeEach(() => {
  fakeTheClock();
  host = document.createElement('div');
  host.style.width = '800px';
  host.style.height = '600px';
  document.body.appendChild(host);
  reader = new ReadiumReader(host);
});

afterEach(async () => {
  await reader.destroy();
  host.remove();
});

test('opens the book at its first page and names its chapters', async () => {
  worker.use(...readiumApi());

  const opened = await openTheBook();

  expect(opened.pageCount).toBe(2);
  expect(opened.locator.locations.position).toBe(1);
  expect(opened.landedAt).toBe('start');
  expect(opened.toc.map((entry) => entry.title)).toEqual(['On Attention', 'Part two']);
  expect(opened.toc[1].children.map((entry) => entry.title)).toEqual(['On Memory']);
  expect(frame()).not.toBeNull();
});

test('a book opened at a requested place opens there', async () => {
  worker.use(...readiumApi());

  const opened = await openTheBookAt(aPositionList().positions[1]);

  expect(opened.landedAt).toBe('requested');
  expect(opened.locator.locations.position).toBe(2);
  await expect.poll(visibleFrameText).toContain('On Memory');
});

test('a position number this publication does not have still opens at the right place', async () => {
  worker.use(...readiumApi({ positions: aDetailedPositionList() }));

  const opened = await openTheBookAt(
    inChapterTwo({ position: 99, progression: 0.5, totalProgression: 0.5 })
  );

  expect(opened.landedAt).toBe('requested');
  expect(opened.locator.locations.position).toBe(3);
  await expect.poll(visibleFrameText).toContain('On Memory');
});

test('a Locator carrying no position at all opens at its resource', async () => {
  worker.use(...readiumApi({ positions: aDetailedPositionList() }));

  const opened = await openTheBookAt(inChapterTwo({}));

  expect(opened.landedAt).toBe('requested');
  // The head of the resource: nothing in the locator says where inside it to go.
  expect(opened.locator.locations.position).toBe(2);
  await expect.poll(visibleFrameText).toContain('On Memory');
});

test('a progression inside a split resource opens at the position covering it', async () => {
  worker.use(...readiumApi({ positions: aDetailedPositionList() }));

  const opened = await openTheBookAt(inChapterTwo({ progression: 0.5 }));

  expect(opened.landedAt).toBe('requested');
  // Not 2, which is where the resource begins.
  expect(opened.locator.locations.position).toBe(3);
  // A position is a third of this chapter, so only the progression tells landing
  // part-way through it from landing at the top of the third that covers it.
  expect(opened.locator.locations.progression).toBeGreaterThan(1 / 3);
});

test('a place in a resource this publication has not got opens the book at the start', async () => {
  worker.use(...readiumApi());

  const opened = await openTheBookAt({
    href: 'resources/OEBPS/nowhere.xhtml',
    type: 'application/xhtml+xml',
    locations: { position: 1, progression: 0 },
  });

  expect(opened.landedAt).toBe('start');
  expect(opened.locator.locations.position).toBe(1);
  await expect.poll(visibleFrameText).toContain('On Attention');
});

test("the book reports the font-size range the engine's own editor honours", async () => {
  worker.use(...readiumApi());

  const opened = await openTheBook();

  expect(opened.fontSizeRange).toEqual(fontSizeRangeConfig.range);
});

test('opening with an appearance paints it into the book', async () => {
  worker.use(...readiumApi());

  await reader.open(MANIFEST_URL, { appearance: AN_APPEARANCE });

  await expect.poll(() => userProperty('fontSize')).toBe('100%');
  expect(userProperty('backgroundColor')).toBe(AN_APPEARANCE.pageBackgroundColor);
  expect(userProperty('textColor')).toBe(AN_APPEARANCE.pageTextColor);
  // The book's own stylesheet is still the one setting lines and typefaces.
  expect(userProperty('textAlign')).toBe('');
  expect(userProperty('bodyHyphens')).toBe('');
  expect(userProperty('fontFamily')).toBe('');
  expect(userProperty('lineHeight')).toBe('');
});

test('setAppearance reaches a book already on screen', async () => {
  worker.use(...readiumApi());
  await reader.open(MANIFEST_URL, { appearance: AN_APPEARANCE });
  await expect.poll(() => userProperty('fontSize')).toBe('100%');

  await reader.setAppearance({
    fontSize: 1.5,
    typeface: 'humanist',
    lineHeight: 1.8,
    paragraphSpacing: 1,
    paragraphIndent: 1.5,
    textAlign: 'justify',
    hyphens: true,
    columnCount: null,
    pageBackgroundColor: '#1c1917',
    pageTextColor: '#f5f5f4',
  });

  await expect.poll(() => userProperty('textAlign')).toBe('justify');
  await expect.poll(() => userProperty('lineHeight')).toBe('1.8');
  await expect.poll(() => userProperty('paraSpacing')).toBe('1rem');
  await expect.poll(() => userProperty('paraIndent')).toBe('1.5rem');
  await expect.poll(() => userProperty('backgroundColor')).toBe('#1c1917');
  await expect.poll(() => userProperty('textColor')).toBe('#f5f5f4');
  await expect.poll(() => userProperty('fontSize')).toBe('150%');
  await expect.poll(() => userProperty('bodyHyphens')).toBe('auto');
  await expect.poll(() => userProperty('fontFamily')).toMatch(/^Seravek, Calibri/);
});

test('next and previous turn the page and report where the reader is', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  const recorded = recordEvents();

  await reader.next();
  await expect.poll(() => recorded.positions).toContain(2);

  recorded.clear();
  await reader.previous();
  await expect.poll(() => recorded.positions).toContain(1);
});

test('the pages left in a chapter count down as the reader turns them', async () => {
  worker.use(...readiumApi());
  const opened = await openTheBookAt(aPositionList().positions[1]);
  const recorded = recordEvents();
  const atTheStart = opened.pagesLeftInChapter!;
  // Chapter two is 240 paragraphs, many screens at this size.
  expect(atTheStart).toBeGreaterThan(1);

  await reader.next();

  await expect.poll(() => last(recorded.pagesLeft)).toBe(atTheStart - 1);
});

test('the pages left end at the subchapter that follows, not the chapter around it', async () => {
  const manifest = aManifest();
  manifest.toc![1].children![0].children = [
    {
      href: `resources/OEBPS/chapter2.xhtml#${CHAPTER_TWO_SECOND_HALF}`,
      title: 'The second half',
    },
  ];
  worker.use(...readiumApi({ manifest }));
  const opened = await openTheBookAt(aPositionList().positions[1]);
  const recorded = recordEvents();

  for (let left = opened.pagesLeftInChapter!; left > 0; left -= 1) {
    await reader.next();
    await expect.poll(() => last(recorded.pagesLeft)).toBe(left - 1);
  }
  await reader.next();

  // Into the second half, whose own pages run to the end of the chapter.
  await expect.poll(() => last(recorded.pagesLeft) ?? 0).toBeGreaterThan(0);
});

test('the last page of a chapter has none left', async () => {
  worker.use(...readiumApi());

  const opened = await openTheBook();

  // Chapter one is a heading and one paragraph: a single page.
  expect(opened.pagesLeftInChapter).toBe(0);
});

test('the book names the contents entry it opened at', async () => {
  worker.use(...readiumApi());

  const opened = await openTheBook();

  expect(opened.tocHref).toBe('resources/OEBPS/chapter1.xhtml');
  expect(opened.toc[0].href).toBe('resources/OEBPS/chapter1.xhtml');
});

test('the reported contents entry follows the reader into the next chapter', async () => {
  worker.use(...readiumApi());
  const opened = await openTheBook();
  const recorded = recordEvents();
  const onMemory = opened.toc[1].children[0];

  await reader.next();

  await expect.poll(() => recorded.tocHrefs).toEqual([onMemory.href]);
});

test('a contents entry that declares no media type can be navigated to', async () => {
  worker.use(...readiumApi());
  const opened = await openTheBook();
  const recorded = recordEvents();
  const onMemory = opened.toc[1].children[0];
  expect(onMemory.type).toBe('');

  await reader.goTo({ href: onMemory.href, type: onMemory.type, locations: {} });

  await expect.poll(() => recorded.positions).toContain(2);
});

test('goTo lands on the locator it is given', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  const recorded = recordEvents();

  await reader.goTo(aPositionList().positions[1]);

  await expect.poll(() => recorded.positions).toContain(2);
});

const clickTheLink = (name: string) =>
  userEvent.click(visibleFrame()!, {
    position: centreOf(rangeOver(visibleFrame()!.contentDocument!, name)),
  });

test('a link into the book is reported as followed before the move it causes', async () => {
  worker.use(...readiumApi({ withLinks: true }));
  await openTheBook();
  const events: string[] = [];
  reader.onLinkFollowed(() => events.push('followed'));
  reader.onLocatorChanged((locator) => events.push(locator.href));

  await clickTheLink(LINK_INTO_THE_BOOK);

  await expect.poll(() => events).toContain(CHAPTER_TWO);
  expect(events[0]).toBe('followed');
  expect(events.filter((event) => event === 'followed')).toHaveLength(1);
});

test('a link clicked over a selection is not reported as followed, as Readium does not follow it', async () => {
  worker.use(...readiumApi({ withLinks: true }));
  await openTheBook();
  let followed = 0;
  reader.onLinkFollowed(() => (followed += 1));
  adjustSelectionInBook('rarest and purest');

  await clickTheLink(LINK_INTO_THE_BOOK);

  expect(followed).toBe(0);
});

test('a link out of the book is not reported as followed', async () => {
  worker.use(...readiumApi({ withLinks: true }));
  await openTheBook();
  let followed = 0;
  reader.onLinkFollowed(() => (followed += 1));

  await clickTheLink(LINK_OUT_OF_THE_BOOK);

  expect(followed).toBe(0);
  expect(frame()!.contentWindow!.location.href).toMatch(/^blob:/);
});

test('goTo with a quote lands on its words inside the element the selector names, not on their first occurrence', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  const progressions: (number | undefined)[] = [];
  reader.onLocatorChanged((locator) => progressions.push(locator.locations.progression));

  await reader.goTo({
    ...inChapterTwo({ cssSelector: 'body > p:nth-of-type(200)' }),
    text: { highlight: 'rarest and purest' },
  });

  // The page holding paragraph 200 of 240 reports 0.89; the quote's first occurrence, 0.
  await expect.poll(() => progressions[progressions.length - 1]).toBeGreaterThan(0.5);
});

test('goTo rejects a locator the book does not contain', async () => {
  worker.use(...readiumApi());
  await openTheBook();

  await expect(
    reader.goTo({
      href: 'resources/OEBPS/nowhere.xhtml',
      type: 'application/xhtml+xml',
      locations: {},
    })
  ).rejects.toThrow();
});

test('a decoration in a chapter the reader has not reached is drawn when they get there', async () => {
  worker.use(...readiumApi());

  reader.applyDecorations([
    { ...A_HIGHLIGHT, locator: { ...A_HIGHLIGHT.locator, href: CHAPTER_TWO } },
  ]);
  await openTheBook();
  await expect.poll(() => drawnOn(host)).toEqual([]);

  await reader.next();

  await expect.poll(() => drawnOn(host)).toEqual(['p:Attention']);
});

test('a decoration applied after the book is on screen is drawn too', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  await expect.poll(visibleFrameText).toContain('On Attention');

  reader.applyDecorations([A_HIGHLIGHT]);

  await expect.poll(() => drawnOn(host)).toEqual(['p:Attention']);
});

/** The book with the highlight drawn over its words, and the ids of those tapped. */
const theBookWithAHighlightDrawn = async () => {
  worker.use(...readiumApi());
  const activated: string[] = [];
  reader.onDecorationActivated((id) => activated.push(id));
  reader.applyDecorations([A_HIGHLIGHT]);
  await openTheBook();
  await expect.poll(() => drawnOn(host)).toEqual(['p:Attention']);
  return activated;
};

test('tapping a decoration reports its id', async () => {
  const activated = await theBookWithAHighlightDrawn();

  await userEvent.click(visibleFrame()!, { position: centreOf(drawnRanges(host)[0]) });

  await expect.poll(() => activated).toEqual([A_HIGHLIGHT.id]);
});

/** A finger that came down a page away and lifted here, which is what turning a page does. */
const swipeOnto = (target: Range) => {
  const chapter = visibleFrame()!.contentDocument!;
  const { x, y } = centreOf(target);
  const travel = (type: string, clientX: number) =>
    chapter.dispatchEvent(new PointerEvent(type, { bubbles: true, clientX, clientY: y }));
  travel('pointerdown', x + 200);
  travel('pointerup', x);
};

test('a swipe ending on a decoration leaves it alone, and the tap after it still opens it', async () => {
  const activated = await theBookWithAHighlightDrawn();
  const highlight = drawnRanges(host)[0];

  swipeOnto(highlight);
  await userEvent.click(visibleFrame()!, { position: centreOf(highlight) });

  // Only the tap is reported, and it is reported once: the swipe that ended on the
  // same words would have arrived first, so nothing of it is still on its way.
  await expect.poll(() => activated).toEqual([A_HIGHLIGHT.id]);
});

test('applying an empty set removes what was drawn', async () => {
  worker.use(...readiumApi());
  reader.applyDecorations([A_HIGHLIGHT]);
  await openTheBook();
  await expect.poll(() => drawnOn(host)).toEqual(['p:Attention']);

  reader.applyDecorations([]);

  await expect.poll(() => drawnRanges(host)).toEqual([]);
});

test('selecting words in the book reports where in the book they are', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  await expect.poll(visibleFrameText).toContain('On Attention');
  const recorded = recordEvents();

  selectInBook('rarest and purest');

  await expect.poll(() => recorded.selections).toHaveLength(1);
  const selected = recorded.selections[0];
  expect(selected?.locator.href).toBe('resources/OEBPS/chapter1.xhtml');
  expect(selected?.locator.text?.highlight).toBe('rarest and purest');
  expect(selected?.locator.text?.before).toContain('Attention is the ');
  // The words are in the chapter's only paragraph, and the selector reaches it.
  const selector = selected?.locator.locations.cssSelector;
  expect(selector).toBe('body > p:nth-child(2)');
  expect(visibleFrame()!.contentDocument!.querySelector(selector ?? '')?.tagName).toBe('p');
  // Somewhere on the page, so a popover has something to sit beside.
  expect(selected?.rect.width).toBeGreaterThan(0);
  expect(selected?.rect.height).toBeGreaterThan(0);
});

test('a selection is reported against the chapter it was made in, not the one the book opened at', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  await reader.next();
  await expect.poll(visibleFrameText).toContain('On Memory');
  const recorded = recordEvents();

  selectInBook('rarest and purest');

  await expect.poll(() => recorded.selections).toHaveLength(1);
  expect(recorded.selections[0]?.locator.href).toBe(CHAPTER_TWO);
});

/** The book at its first chapter with `phrase` selected, and that selection already heard. */
const theBookWithWordsSelected = async (phrase: string) => {
  worker.use(...readiumApi());
  await openTheBook();
  await expect.poll(visibleFrameText).toContain('On Attention');
  const recorded = recordEvents();
  selectInBook(phrase);
  await expect.poll(() => recorded.selections).toHaveLength(1);
  return recorded;
};

test('a selection dragged out after the pointer went up is reported at its new extent', async () => {
  const recorded = await theBookWithWordsSelected('rarest');

  // What a touch handle does: the range grows with no pointer event to say so.
  adjustSelectionInBook('rarest and purest');

  await expect.poll(() => recorded.selections).toHaveLength(2);
  expect(recorded.selections[1]?.locator.text?.highlight).toBe('rarest and purest');
});

test('the pointer going up and the selection settling report one passage between them', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  await expect.poll(visibleFrameText).toContain('On Attention');
  const recorded = recordEvents();

  selectInBook('rarest and purest');
  await afterTheSelectionSettles();

  expect(recorded.selections).toHaveLength(1);
});

test('letting a selection go is reported once, and tapping on is not reported at all', async () => {
  const recorded = await theBookWithWordsSelected('generosity');

  tapTheBook();
  await expect.poll(() => recorded.selections).toHaveLength(2);
  expect(recorded.selections[1]).toBeNull();

  tapTheBook();
  tapTheBook();
  expect(recorded.selections).toHaveLength(2);
});

test('clearSelection empties the selection in the book and reports it let go', async () => {
  const recorded = await theBookWithWordsSelected('generosity');

  reader.clearSelection();

  expect(recorded.selections).toHaveLength(2);
  expect(recorded.selections[1]).toBeNull();
  expect(visibleFrame()!.contentDocument!.getSelection()?.rangeCount).toBe(0);
  await afterTheSelectionSettles();
  expect(recorded.selections).toHaveLength(2);
});

test('a listener let go of mid-report still hears the selection being reported', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  await expect.poll(visibleFrameText).toContain('On Attention');
  const heard: string[] = [];
  // What an unmount does: one subscriber going away takes another with it.
  let dropTheSecond = () => {};
  reader.onSelectionChanged(() => {
    heard.push('first');
    dropTheSecond();
  });
  dropTheSecond = reader.onSelectionChanged(() => heard.push('second'));

  selectInBook('rarest');

  await expect.poll(() => heard).toEqual(['first', 'second']);
});

/** One finger on the page, at a point along the axis a swipe travels. */
const aFingerAt = (target: EventTarget, x: number) =>
  new Touch({ identifier: 1, target, clientX: x, clientY: 200 });

/** A finger dragged leftwards across the chapter, which is how a page is turned on a phone. */
const dragAcrossTheBook = () => {
  const chapter = visibleFrame()!.contentDocument!;
  const touch = (type: string, x?: number) =>
    chapter.dispatchEvent(
      new TouchEvent(type, {
        bubbles: true,
        touches: x === undefined ? [] : [aFingerAt(chapter.body, x)],
      })
    );
  touch('touchstart', 400);
  touch('touchmove', 300);
  touch('touchmove', 200);
  touch('touchend');
};

const selectedText = () => visibleFrame()!.contentDocument!.getSelection()?.toString() ?? '';

test('a touch drag over selected words leaves the selection standing', async () => {
  const recorded = await theBookWithWordsSelected('rarest and purest');

  dragAcrossTheBook();

  await afterTheSelectionSettles();
  expect(selectedText()).toBe('rarest and purest');
  expect(recorded.selections).toHaveLength(1);
  expect(recorded.positions).toEqual([]);
});

test('letting the selection go hands touch back to the page turner', async () => {
  const recorded = await theBookWithWordsSelected('rarest and purest');
  reader.clearSelection();

  dragAcrossTheBook();

  await expect.poll(() => recorded.positions.length).toBeGreaterThan(0);
});

test('the caret a tap leaves behind hands touch back too', async () => {
  const recorded = await theBookWithWordsSelected('rarest and purest');
  // What a tap in the book leaves: a range still there, with nothing in it.
  visibleFrame()!.contentDocument!.getSelection()!.collapseToStart();

  dragAcrossTheBook();

  await expect.poll(() => recorded.positions.length).toBeGreaterThan(0);
});

/** The chapter the reader is looking at, which is where every tap below lands. */
const chapterOnScreen = () => visibleFrame()!.contentDocument!;

/** Words selected on one page of the second chapter and extended onto the next one. */
const aPassageAcrossTwoPages = async () => {
  worker.use(...readiumApi());
  await openTheBook();
  // The second chapter is the one long enough to be many pages.
  await reader.next();
  await expect.poll(visibleFrameText).toContain('On Memory');
  const recorded = recordEvents();
  const chapter = chapterOnScreen();
  const firstParagraph = paragraphsOnThePage(chapter)[0];
  selectInBook('rarest', firstParagraph);
  await expect.poll(() => recorded.selections).toHaveLength(1);

  reader.startSelectionExtension();
  await reader.next();
  await expect.poll(() => paragraphsOnThePage(chapter)[0]).toBeGreaterThan(firstParagraph);
  tapAt(chapter, endOf(rangeOver(chapter, 'generosity', paragraphsOnThePage(chapter)[0])));

  await expect.poll(() => recorded.selections).toHaveLength(3);
  return recorded.selections[2];
};

/** The book with a passage extended onto a tapped word, which is what the engine holds. */
const aPassageExtended = async (upTo = 'generosity') => {
  const recorded = await theBookWithWordsSelected('rarest');
  const chapter = chapterOnScreen();
  reader.startSelectionExtension();
  tapAt(chapter, endOf(rangeOver(chapter, upTo)));
  await expect.poll(() => recorded.selections).toHaveLength(3);
  return recorded;
};

test('a selection extended to a word further down the page runs from one to the other', async () => {
  const recorded = await aPassageExtended();

  expect(recorded.selections[2]?.locator.text?.highlight).toBe(
    'rarest and purest form of generosity'
  );
});

test('a selection extended after a page turn reaches the words tapped on the new page', async () => {
  const selected = await aPassageAcrossTwoPages();

  expect(selected?.locator.href).toBe(CHAPTER_TWO);
  const quote = selected?.locator.text?.highlight ?? '';
  expect(quote.startsWith('rarest and purest')).toBe(true);
  expect(quote.endsWith('generosity')).toBe(true);
});

test('a selection spanning two pages is reported at the part of it on screen', async () => {
  const selected = await aPassageAcrossTwoPages();

  const page = host.getBoundingClientRect();
  expect(selected?.rect.x).toBeGreaterThanOrEqual(page.x);
  expect((selected?.rect.x ?? 0) + (selected?.rect.width ?? 0)).toBeLessThanOrEqual(
    page.x + page.width
  );
});

test('starting an extension lets the selection go', async () => {
  const recorded = await theBookWithWordsSelected('rarest and purest');

  reader.startSelectionExtension();

  expect(chapterOnScreen().getSelection()?.rangeCount).toBe(0);
  expect(recorded.selections).toHaveLength(2);
  expect(recorded.selections[1]).toBeNull();
});

test('a tap before where the selection starts is reported as a quote reading forwards', async () => {
  const recorded = await theBookWithWordsSelected('purest form');
  const chapter = chapterOnScreen();
  reader.startSelectionExtension();

  // The second time the chapter says it: the first is in the heading.
  tapAt(chapter, startOf(rangeOver(chapter, 'Attention', 2)));

  await expect.poll(() => recorded.selections).toHaveLength(3);
  expect(recorded.selections[2]?.locator.text?.highlight).toBe('Attention is the rarest and');
});

test('a tap in another chapter is refused, and the words are still there to extend', async () => {
  const recorded = await theBookWithWordsSelected('rarest and purest');
  let refusals = 0;
  reader.onSelectionExtensionRefused(() => (refusals += 1));
  reader.startSelectionExtension();

  await reader.next();
  await expect.poll(visibleFrameText).toContain('On Memory');
  const elsewhere = chapterOnScreen();
  tapAt(elsewhere, endOf(rangeOver(elsewhere, 'generosity')));

  await expect.poll(() => refusals).toBe(1);
  expect(recorded.selections).toHaveLength(2);

  await reader.previous();
  await expect.poll(visibleFrameText).toContain('On Attention');
  const chapter = chapterOnScreen();
  tapAt(chapter, endOf(rangeOver(chapter, 'form')));

  await expect.poll(() => recorded.selections).toHaveLength(3);
  expect(recorded.selections[2]?.locator.text?.highlight).toBe('rarest and purest form');
});

test('a cancelled extension leaves a tap reporting nothing', async () => {
  const recorded = await theBookWithWordsSelected('rarest');
  const chapter = chapterOnScreen();
  reader.startSelectionExtension();

  reader.cancelSelectionExtension();
  tapAt(chapter, endOf(rangeOver(chapter, 'generosity')));

  await afterTheSelectionSettles();
  expect(recorded.selections).toHaveLength(2);
  expect(selectedText()).toBe('');
});

test('the tap that ends an extension never reaches the book as a click', async () => {
  const recorded = await theBookWithWordsSelected('rarest');
  const chapter = chapterOnScreen();
  // What a link in the book, or a footnote of its own making, would be listening for.
  const clicks: string[] = [];
  chapter.addEventListener('click', () => clicks.push('click'));
  reader.startSelectionExtension();

  await userEvent.click(visibleFrame()!, { position: endOf(rangeOver(chapter, 'generosity')) });

  await expect.poll(() => recorded.selections).toHaveLength(3);
  expect(clicks).toEqual([]);
});

test('the tap that ends an extension does not activate the decoration it lands on', async () => {
  const activated = await theBookWithAHighlightDrawn();
  const recorded = recordEvents();
  selectInBook('generosity');
  await expect.poll(() => recorded.selections).toHaveLength(1);
  reader.startSelectionExtension();

  await userEvent.click(visibleFrame()!, { position: centreOf(drawnRanges(host)[0]) });

  await expect.poll(() => recorded.selections).toHaveLength(3);
  expect(activated).toEqual([]);
});

test('a tap that extends nothing leaves the decoration under it alone', async () => {
  const activated = await theBookWithAHighlightDrawn();
  const recorded = recordEvents();
  // The words the highlight is drawn over, so the tap below lands on both at once.
  selectInBook('Attention', 2);
  await expect.poll(() => recorded.selections).toHaveLength(1);
  reader.startSelectionExtension();

  // Back onto where the passage starts, which picks no words at all.
  await userEvent.click(visibleFrame()!, { position: startOf(drawnRanges(host)[0]) });

  await afterTheSelectionSettles();
  expect(activated).toEqual([]);
});

/** WebKit taking back a selection the engine made of its own accord. */
const theBrowserDropsTheSelection = async () => {
  chapterOnScreen().getSelection()?.removeAllRanges();
  await afterTheSelectionSettles();
};

/** The browser saying the selection changed again, with nothing selected. */
const theSelectionSettlesAgain = async () => {
  chapterOnScreen().dispatchEvent(new Event('selectionchange'));
  await afterTheSelectionSettles();
};

test('a passage the browser takes back on its own is reported again, no longer shown as selected', async () => {
  const recorded = await aPassageExtended();
  expect(recorded.selections[2]?.shownAsSelected).toBe(true);

  await theBrowserDropsTheSelection();

  expect(recorded.selections).toHaveLength(4);
  expect(recorded.selections[3]?.locator.text?.highlight).toBe(
    'rarest and purest form of generosity'
  );
  expect(recorded.selections[3]?.shownAsSelected).toBe(false);
});

test('the passage the browser took back is reported once, however often the selection settles', async () => {
  const recorded = await aPassageExtended();
  await theBrowserDropsTheSelection();
  expect(recorded.selections).toHaveLength(4);

  await theSelectionSettlesAgain();

  expect(recorded.selections).toHaveLength(4);
});

test('a tap after the browser took the passage back lets it go', async () => {
  const recorded = await aPassageExtended();
  await theBrowserDropsTheSelection();

  tapTheBook();

  await expect.poll(() => recorded.selections).toHaveLength(5);
  expect(recorded.selections[4]).toBeNull();
});

test('a new selection replaces the passage being held', async () => {
  const recorded = await aPassageExtended();
  await theBrowserDropsTheSelection();

  selectInBook('generosity');

  await expect.poll(() => recorded.selections).toHaveLength(5);
  expect(recorded.selections[4]?.locator.text?.highlight).toBe('generosity');
  expect(recorded.selections[4]?.shownAsSelected).toBe(true);
});

test('clearSelection lets go of a passage being held for good', async () => {
  const recorded = await aPassageExtended();
  await theBrowserDropsTheSelection();

  reader.clearSelection();

  expect(recorded.selections).toHaveLength(5);
  expect(recorded.selections[4]).toBeNull();
  await theSelectionSettlesAgain();
  expect(recorded.selections).toHaveLength(5);
});

test('a selection the reader dragged is let go when the browser drops it', async () => {
  const recorded = await theBookWithWordsSelected('rarest and purest');

  await theBrowserDropsTheSelection();

  expect(recorded.selections).toHaveLength(2);
  expect(recorded.selections[1]).toBeNull();
});

/** The selection the UI is left showing. */
const lastReported = (selections: (EbookSelection | null)[]) => selections[selections.length - 1];

/** The reader pressing Extend and tapping the last word of the chapter's sentence. */
const extendOntoGenerosity = async () => {
  const chapter = chapterOnScreen();
  reader.startSelectionExtension();
  tapAt(chapter, endOf(rangeOver(chapter, 'generosity')));
  await afterTheSelectionSettles();
};

test('a passage the browser took back is extended on from where it started', async () => {
  const recorded = await aPassageExtended('purest');
  await theBrowserDropsTheSelection();

  await extendOntoGenerosity();

  expect(lastReported(recorded.selections)?.locator.text?.highlight).toBe(
    'rarest and purest form of generosity'
  );
});

test('a tap that let the held passage go leaves the next extension nothing to run from', async () => {
  const recorded = await aPassageExtended();
  await theBrowserDropsTheSelection();
  tapTheBook();
  await expect.poll(() => recorded.selections).toHaveLength(5);

  await extendOntoGenerosity();

  expect(recorded.selections).toHaveLength(5);
  expect(lastReported(recorded.selections)).toBeNull();
});

test('clearSelection leaves the next extension nothing to run from', async () => {
  const recorded = await aPassageExtended();
  await theBrowserDropsTheSelection();
  reader.clearSelection();

  await extendOntoGenerosity();

  expect(recorded.selections).toHaveLength(5);
  expect(lastReported(recorded.selections)).toBeNull();
});

test('words dragged while a passage is held are what the next extension runs from', async () => {
  const recorded = await aPassageExtended();
  await theBrowserDropsTheSelection();

  adjustSelectionInBook('purest');
  await extendOntoGenerosity();

  expect(lastReported(recorded.selections)?.locator.text?.highlight).toBe(
    'purest form of generosity'
  );
});

test('a manifest that claims another origin still has its chapters resolve against ours', async () => {
  worker.use(
    ...readiumApi({
      manifest: aManifest({
        links: [
          {
            href: 'https://elsewhere.example/api/v1/readium/books/1/manifest.json',
            rel: 'self',
            type: 'application/webpub+json',
          },
          {
            href: 'positions.json',
            rel: 'http://readium.org/position-list',
            type: 'application/vnd.readium.position-list+json',
          },
        ],
      }),
    })
  );

  await openTheBook();
  await expect.poll(visibleFrameText).toContain('On Attention');

  const base = frame()!.contentDocument!.querySelector('base')!.href;
  expect(base.startsWith(window.location.origin)).toBe(true);
});

test('the manifest and the resources are asked for without a bearer token', async () => {
  const requests: Request[] = [];
  worker.use(...readiumApi({ onRequest: (request) => requests.push(request) }));

  await openTheBook();

  const paths = requests.map((request) => new URL(request.url).pathname);
  expect(paths.some((path) => path.includes('/readium/books/1/resources/'))).toBe(true);
  expect(requests.filter((request) => request.headers.has('authorization'))).toEqual([]);
});

test('a manifest that fails or is not a manifest leaves the publication unavailable', async () => {
  worker.use(http.get(MANIFEST_PATH, () => new HttpResponse(null, { status: 500 })));
  const failed = await openTheBook().catch((error: unknown) => error);

  expect(failed).toBeInstanceOf(PublicationUnavailableError);
  expect(host.children).toHaveLength(0);

  worker.use(http.get(MANIFEST_PATH, () => HttpResponse.html('<!doctype html>')));
  const notAManifest = new ReadiumReader(host);
  const garbled = await notAManifest
    .open(MANIFEST_URL, { appearance: AN_APPEARANCE })
    .catch((error: unknown) => error);

  expect(garbled).toBeInstanceOf(PublicationUnavailableError);
  expect(host.children).toHaveLength(0);
});

test('an arrow key pressed inside the book asks for a page turn', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  await expect.poll(visibleFrameText).toContain('On Attention');
  const recorded = recordEvents();

  visibleFrame()!.contentWindow!.focus();
  await userEvent.keyboard('{ArrowRight}');
  await expect.poll(() => recorded.turns).toEqual(['next']);

  await userEvent.keyboard('{ArrowLeft}');
  await expect.poll(() => recorded.turns).toEqual(['next', 'previous']);

  expect(recorded.positions).toEqual([]);

  recorded.clear();
  visibleFrame()!.blur();
  await userEvent.keyboard('{ArrowRight}');
  await expect.poll(() => recorded.turns).toEqual(['next']);
});

test.each([
  { attack: 'scripts', declared: 'application/xhtml+xml', served: 'application/xhtml+xml' },
  {
    attack: 'scripts',
    declared: 'application/xhtml+xml; charset=utf-8',
    served: 'application/octet-stream',
  },
  {
    attack: 'doctype breakout',
    declared: 'application/xhtml+xml',
    served: 'application/xhtml+xml',
  },
  { attack: 'late head', declared: 'application/xhtml+xml', served: 'application/xhtml+xml' },
] as const)(
  'a book cannot run its own scripts: $attack, declared $declared, served $served',
  async ({ attack, declared, served }) => {
    const manifest = aManifest();
    manifest.readingOrder[0].type = declared;
    worker.use(...readiumApi({ hostile: attack, firstChapterContentType: served, manifest }));

    // Unsanitised, a chapter's meta refresh navigates the frame away and the open
    // never settles, so the text is waited for first: that is what has to report it.
    const opening = openTheBook();
    opening.catch(() => undefined);
    await expect.poll(visibleFrameText, { timeout: 5_000 }).toContain('On Attention');
    await opening;

    expect(document.body.getAttribute('data-pwned')).toBeNull();
    expect(frame()!.contentWindow!.location.href).toMatch(/^blob:/);
  }
);

test('destroy removes the book from the page and can be called twice', async () => {
  worker.use(...readiumApi());
  await openTheBook();

  await reader.destroy();

  expect(frame()).toBeNull();
  expect(host.children).toHaveLength(0);
  await expect(reader.destroy()).resolves.toBeUndefined();
});

test('aborting an open leaves nothing behind', async () => {
  const controller = new AbortController();
  worker.use(
    ...readiumApi({
      onRequest: (request) => {
        if (request.url.includes('/resources/')) controller.abort();
      },
    })
  );

  await expect(openTheBook(controller.signal)).rejects.toThrow();

  expect(frame()).toBeNull();
  expect(host.children).toHaveLength(0);
});

test(
  'aborting while the host has no size settles instead of hanging',
  { timeout: 3_000 },
  async () => {
    worker.use(...readiumApi());
    host.style.width = '0';
    host.style.height = '0';
    const controller = new AbortController();

    const opening = openTheBook(controller.signal);
    await vi.advanceTimersByTimeAsync(100);
    controller.abort();

    await expect(opening).rejects.toThrow();
    expect(host.children).toHaveLength(0);
  }
);

test('destroying while the host has no size settles the open', { timeout: 3_000 }, async () => {
  worker.use(...readiumApi());
  host.style.width = '0';
  host.style.height = '0';

  const opening = openTheBook();
  await vi.advanceTimersByTimeAsync(100);
  void reader.destroy();

  await expect(opening).rejects.toThrow();
  expect(host.children).toHaveLength(0);
});

test('a page turn settles when the reader is destroyed as the next chapter appears', async () => {
  worker.use(...readiumApi());
  await openTheBook();
  // Readium shows a chapter's frame a few microtasks before it reports it loaded.
  const chapterShown = new MutationObserver(() => {
    if (visibleFrameText().includes('On Memory')) void reader.destroy();
  });
  chapterShown.observe(host, { subtree: true, attributeFilter: ['style'] });

  await expect(reader.next()).resolves.toBeUndefined();

  expect(frame()).toBeNull();
  chapterShown.disconnect();
});

/**
 * Each Page View is reported by where its text starts and ends, for the reader
 * to send.
 */

/** The counting chapter's words wholly on screen, in reading order. */
const wordsOnScreen = (): string[] => {
  const chapter = visibleFrame()!.contentDocument!;
  const view = chapter.defaultView!;
  return [...chapter.querySelectorAll('p')].flatMap((paragraph) => {
    const text = paragraph.firstChild as Text;
    return [...text.data.matchAll(/word\d+/g)].flatMap((match) => {
      const range = chapter.createRange();
      range.setStart(text, match.index);
      range.setEnd(text, match.index + match[0].length);
      const rect = range.getBoundingClientRect();
      const isShown = rect.left >= 0 && rect.right <= view.innerWidth && rect.width > 0;
      return isShown ? [match[0]] : [];
    });
  });
};

const recordPageViews = () => {
  const pageViews: (EbookPageText | null)[] = [];
  reader.onPageViewShown(({ pageView }) => pageViews.push(pageView));
  return pageViews;
};

/** The book open on its first page, and every Page View it reports from that one on. */
const thePageViewsOfAnOpenBook = async (
  options: Parameters<typeof readiumApi>[0] = { counting: true }
) => {
  worker.use(...readiumApi(options));
  const pageViews = recordPageViews();
  await openTheBook();
  await expect.poll(() => pageViews.length).toBe(1);
  return pageViews;
};

const firstWordOf = (locator: EbookLocator | undefined) => locator?.text?.highlight?.split(' ')[0];

const lastWordOf = (locator: EbookLocator | undefined) =>
  locator?.text?.highlight?.split(' ').pop();

test('a Page View is reported by the first and the last words on it', async () => {
  const pageViews = await thePageViewsOfAnOpenBook();

  await reader.next();

  await expect.poll(() => firstWordOf(last(pageViews)?.start)).toBe(wordsOnScreen()[0]);
  expect(lastWordOf(last(pageViews)?.end)).toBe(last(wordsOnScreen()));
  expect(last(pageViews)?.start.locations.cssSelector).toMatch(/^body > p:nth-child\(\d+\)$/);
});

test('the first Page View of a chapter starts at its heading', async () => {
  const pageViews = await thePageViewsOfAnOpenBook();

  expect(last(pageViews)?.start.text?.highlight).toMatch(/^On Counting word1 /);
  expect(lastWordOf(last(pageViews)?.end)).toBe(last(wordsOnScreen()));
});

test('a page Readium reports more than once is one Page View', async () => {
  const pageViews = await thePageViewsOfAnOpenBook();
  const recorded = recordEvents();

  await reader.next();
  await expect.poll(() => pageViews.length).toBe(2);
  await afterFrames(4);

  expect(recorded.positions.length).toBeGreaterThan(0);
  expect(pageViews).toHaveLength(2);
});

test('going back to a page is another Page View', async () => {
  const pageViews = await thePageViewsOfAnOpenBook();

  await reader.next();
  await expect.poll(() => pageViews.length).toBe(2);
  await reader.previous();

  await expect.poll(() => pageViews.length).toBe(3);
  expect(pageViews[2]).toEqual(pageViews[0]);
});

test('a new font size is another Page View, even of the same words', async () => {
  // Chapter one is a heading and one paragraph, on screen whole at either size.
  const pageViews = await thePageViewsOfAnOpenBook({});

  await reader.setAppearance({ ...AN_APPEARANCE, fontSize: 1.25 });

  await expect.poll(() => pageViews.length).toBe(2);
  expect(pageViews[1]).toEqual(pageViews[0]);
  await afterFrames(4);
  expect(pageViews).toHaveLength(2);
});

test('the Page View after a new font size ends where the larger text does', async () => {
  const pageViews = await thePageViewsOfAnOpenBook();

  await reader.setAppearance({ ...AN_APPEARANCE, fontSize: 1.25 });

  await expect.poll(() => pageViews.length).toBe(2);
  expect(lastWordOf(pageViews[1]?.end)).toBe(last(wordsOnScreen()));
  expect(lastWordOf(pageViews[1]?.end)).not.toBe(lastWordOf(pageViews[0]?.end));
});

test('a turned page is reported as one, and a new font size is not', async () => {
  const pageViews = await thePageViewsOfAnOpenBook();
  const turnedTo: unknown[] = [];
  reader.onPageViewShown(({ pageView, isPageTurn }) => isPageTurn && turnedTo.push(pageView));

  await reader.setAppearance({ ...AN_APPEARANCE, fontSize: 1.25 });
  await expect.poll(() => pageViews.length).toBe(2);
  await afterFrames(4);
  expect(turnedTo).toEqual([]);

  await reader.next();
  await expect.poll(() => pageViews.length).toBe(3);

  expect(turnedTo).toEqual([pageViews[2]]);
});

test('finishing the landing on another page is no page turn', async () => {
  const pageViews = await thePageViewsOfAnOpenBook();
  const turnedTo: unknown[] = [];
  reader.onPageViewShown(({ pageView, isPageTurn }) => isPageTurn && turnedTo.push(pageView));

  await reader.finishLanding({ ...aPositionList().positions[0], locations: { progression: 1 } });
  await expect.poll(() => pageViews.length).toBe(2);
  await afterFrames(4);

  expect(turnedTo).toEqual([]);
});

test('two columns side by side are one Page View, from the left one to the right one', async () => {
  host.style.width = '1400px';
  worker.use(...readiumApi({ counting: true }));
  const pageViews = recordPageViews();
  await reader.open(MANIFEST_URL, { appearance: { ...AN_APPEARANCE, columnCount: 2 } });
  await expect.poll(() => pageViews.length).toBe(1);

  await reader.next();
  await expect.poll(() => pageViews.length).toBe(2);
  await afterFrames(4);

  const chapter = visibleFrame()!.contentDocument!;
  const end = rangeOver(chapter, lastWordOf(pageViews[1]?.end)!);
  expect(end.getBoundingClientRect().left).toBeGreaterThan(chapter.defaultView!.innerWidth / 2);
  expect(firstWordOf(pageViews[1]?.start)).toBe(wordsOnScreen()[0]);
  expect(lastWordOf(pageViews[1]?.end)).toBe(last(wordsOnScreen()));
  expect(pageViews).toHaveLength(2);
});

test('a page colour starts no Page View', async () => {
  const pageViews = await thePageViewsOfAnOpenBook();

  await reader.setAppearance({ ...AN_APPEARANCE, pageBackgroundColor: '#1c1917' });
  await expect.poll(() => userProperty('backgroundColor')).toBe('#1c1917');
  await afterFrames(4);

  expect(pageViews).toHaveLength(1);
});

test('the last page of a chapter ends at its last word', async () => {
  const pageViews = await thePageViewsOfAnOpenBook();

  await reader.goTo({ ...aPositionList().positions[0], locations: { progression: 1 } });

  await expect.poll(() => lastWordOf(last(pageViews)?.end)).toBe('word2400');
  expect(firstWordOf(last(pageViews)?.start)).toBe(wordsOnScreen()[0]);
});

test('a page with no text on it is reported as nothing to measure', async () => {
  worker.use(...readiumApi({ picture: true }));
  const pageViews = recordPageViews();

  await openTheBook();

  await expect.poll(() => pageViews).toEqual([null]);
});
