import {
  PublicationUnavailableError,
  type EbookAppearance,
  type EbookDecoration,
  type EbookLocator,
  type EbookPageText,
  type EbookReader,
  type EbookSelection,
  type EbookTocEntry,
  type OpenEbookOptions,
  type OpenedEbook,
  type PageTurnDirection,
  type ShownPageView,
} from '@/components/reader/engine/EbookReader.ts';
import { listenerSet } from '@/components/reader/engine/listeners.ts';
import { bundledFontInjectables } from '@/components/reader/engine/readium/bundledFonts.ts';
import {
  PAGE_TURN_KEYS,
  fromEbookLocator,
  toDecoration,
  toEbookLocator,
  toEpubPreferences,
  tocEntriesFrom,
} from '@/components/reader/engine/readium/conversions.ts';
import { GestureWatch } from '@/components/reader/engine/readium/GestureWatch.ts';
import { landingFor } from '@/components/reader/engine/readium/landing.ts';
import {
  chapterStartsIn,
  pagesLeftInChapterAt,
  resourceLayoutIn,
  tocEntryIdsIn,
} from '@/components/reader/engine/readium/pagesLeftInChapter.ts';
import { sanitizingFetcher } from '@/components/reader/engine/readium/sanitizeResponse.ts';
import { pageViewIn } from '@/components/reader/engine/readium/screenEdges.ts';
import { type EbookResource } from '@/components/reader/engine/readium/selectionLocator.ts';
import { SelectionTracker } from '@/components/reader/engine/readium/SelectionTracker.ts';
import { EpubNavigator, type EpubNavigatorListeners } from '@readium/navigator';
import { Layout, Manifest, Publication, type Locator, type TimelineItem } from '@readium/shared';
import { isEqual, partition } from 'lodash';

const DESTROY_TIMEOUT_MS = 2000;

/**
 * How long a jump waits for a move Readium is already making — one it started
 * itself to follow a link in the book — before giving up on the jump.
 */
const BUSY_WAIT_MS = 2000;
const BUSY_RETRY_MS = 50;

const RELAYOUT_SETTLE_MS = 150;

const NOT_A_PLACE = 'That locator does not name a place in this book.';

const CONTAINER_MARKER = 'data-ebook-reader';

// Readium keys decorations by group, replacing a whole group at a time and
// telling an observer only about its own, so the highlights own one name.
const DECORATION_GROUP = 'crossbill-highlights';

// No observer registers for this group, so Readium never hit-tests it and a tap
// reaches the highlight underneath.
const UNTAPPABLE_DECORATION_GROUP = 'crossbill-underlines';

// What moves the page inside the frame without a call to this reader: a swipe, and in a
// book that scrolls the wheel and the keys as well.
const PAGED_GESTURES = ['touchmove'] as const;
const SCROLLED_GESTURES = [...PAGED_GESTURES, 'wheel', 'keydown'] as const;

// Readium appends its frames with no dimensions at all, so every one of them
// would render at the browser's default 300x150 box. Only the reflowable pool
// appends them to the container; the fixed-layout one positions its own wrappers.
const FRAME_STYLE = `[${CONTAINER_MARKER}] > .readium-navigator-iframe {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  border: none;
}`;

const whenSized = (element: HTMLElement, signal: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const isSized = () => element.clientWidth > 0 && element.clientHeight > 0;
    if (isSized()) {
      resolve();
      return;
    }
    if (signal.aborted) {
      reject(signal.reason as Error);
      return;
    }
    const observer = new ResizeObserver(() => {
      if (!isSized()) return;
      observer.disconnect();
      resolve();
    });
    // An element that never gains a size would leave the wait pending for as
    // long as the page lives.
    signal.addEventListener(
      'abort',
      () => {
        observer.disconnect();
        reject(signal.reason as Error);
      },
      { once: true }
    );
    observer.observe(element);
  });

// Readium hands a link with one of these to `handleLocator` rather than following it.
const LINKS_OUT_OF_THE_BOOK = ['http://', 'https://', 'mailto:', 'tel:'];

/** Whether a click on this target is one Readium answers by moving the book to where a link points. */
const followsALinkInTheBook = (target: EventTarget | null): boolean => {
  // By node type, not `instanceof`: the target belongs to the frame's realm.
  const node = target as Node | null;
  const element = node?.nodeType === Node.ELEMENT_NODE ? (node as Element) : node?.parentElement;
  const href = element?.closest('a[href]')?.getAttribute('href');
  return href != null && !LINKS_OUT_OF_THE_BOOK.some((prefix) => href.startsWith(prefix));
};

/**
 * What a relayout changes: the frame's size, or a setting Readium writes on its root other than a
 * colour. A swipe past a chapter's edge writes a `transform` there, which lays nothing out.
 */
const layoutOf = (frame: Window): string => {
  const style = frame.document.documentElement.style;
  const settings = [...style]
    .filter((name) => !/color|^transform$/i.test(name))
    .map((name) => `${name}:${style.getPropertyValue(name)}`);
  return [frame.innerWidth, frame.innerHeight, ...settings].join(' ');
};

interface MeasuredPageView {
  pageView: EbookPageText;
  layout: string;
}

/** Whether the same chapter was laid out again between two Page Views. */
const isRelayout = (
  before: MeasuredPageView | null | undefined,
  after: MeasuredPageView | null
): boolean =>
  !!before &&
  !!after &&
  before.pageView.start.href === after.pageView.start.href &&
  before.layout !== after.layout;

/** The reader engine on `@readium/navigator`'s `EpubNavigator`. Single-use. */
export class ReadiumReader implements EbookReader {
  private readonly locatorListeners = listenerSet<EbookLocator>();
  private readonly pageTurnListeners = listenerSet<PageTurnDirection>();
  private readonly tocEntryListeners = listenerSet<string | null>();
  private readonly pagesLeftInChapterListeners = listenerSet<number | null>();
  private readonly decorationListeners = listenerSet<string>();
  private readonly linkListeners = listenerSet<void>();
  private readonly pageViewListeners = listenerSet<ShownPageView>();
  private readonly destruction = new AbortController();
  /** Tells a tap on the page from the swipe that turns it, for whoever acts on one. */
  private readonly gestures = new GestureWatch();
  /** Each resource of the publication by the URL its frame is built around. */
  private readonly resources = new Map<string, EbookResource>();
  private readonly selection: SelectionTracker;
  private decorations: EbookDecoration[] = [];
  private positions: Locator[] = [];
  private toc: EbookTocEntry[] = [];
  private chapterStarts: number[] = [];
  /** The window each resource was last loaded into, by its href. */
  private readonly frames = new Map<string, Window>();
  private pagesLeftInChapter: number | null = null;
  /** The Page View last reported, with the layout it was measured in. */
  private shownPageView: MeasuredPageView | null | undefined;
  /** Whether the reader has done something that can move the page since the last Page View. */
  private isMoveAsked = false;
  private relayoutTimer: ReturnType<typeof setTimeout> | undefined;
  private navigator: EpubNavigator | undefined;
  private wrapper: HTMLDivElement | undefined;
  private isOpened = false;
  private isDestroyed = false;

  constructor(private readonly host: HTMLElement) {
    // In the body, not as a field initialiser: those run before the parameter
    // property is assigned, and the tracker is handed the host.
    this.selection = new SelectionTracker(
      host,
      (frame) => this.resources.get(frame.document.baseURI),
      this.gestures
    );
  }

  async open(
    manifestUrl: string,
    { appearance, initialLocator, signal }: OpenEbookOptions
  ): Promise<OpenedEbook> {
    signal?.throwIfAborted();
    if (this.isOpened) throw new Error('A reader opens one book; build another one.');
    this.isOpened = true;

    const publication = await this.publicationFrom(manifestUrl, signal);
    await this.checkpoint(signal);

    this.mapResources(publication);

    // A book with no position list is still readable; it just has no page numbers.
    const positions = await publication.positionsFromManifest().catch(() => []);
    await this.checkpoint(signal);
    const toc = tocEntriesFrom(publication.toc?.items ?? []);
    this.positions = positions;
    this.toc = toc;
    this.chapterStarts = chapterStartsIn(toc, positions);

    // Readium sizes its frames from the container's parent and never recovers
    // from a 0x0 start.
    await whenSized(this.host, this.until(signal));
    await this.checkpoint(signal);

    const landing = initialLocator ? landingFor(fromEbookLocator(initialLocator), positions) : null;

    const navigator = new EpubNavigator(
      this.mountContainer(),
      publication,
      this.navigatorListeners(),
      positions,
      landing ?? undefined,
      {
        preferences: toEpubPreferences(appearance),
        defaults: {},
        keyboardPeripherals: PAGE_TURN_KEYS,
        injectables: bundledFontInjectables(),
      }
    );
    this.navigator = navigator;
    // A group is activatable only for an observer that handles activation, so a
    // stub here would leave every decoration in the book inert.
    navigator.registerDecorationObserver(DECORATION_GROUP, {
      onDecorationActivated: ({ decoration }) => {
        // A finger that swiped the chapter aside lifts wherever the new page landed
        // under it, and a highlight it happens to land on was not asked for.
        if (!this.gestures.isTap()) return false;
        this.decorationListeners.notify(decoration.id);
        return true;
      },
    });
    // Whatever was handed over before the navigator existed.
    this.applyDecorations(this.decorations);

    await navigator.load();
    // The frame pool lays out from measurements that are final only once the
    // browser has painted the frames it just added.
    await new Promise((resolve) => requestAnimationFrame(resolve));
    await navigator.resizeHandler();
    await this.checkpoint(signal);

    this.pagesLeftInChapter = this.pagesLeftInChapterAt(navigator.currentLocator);
    return {
      pageCount: positions.length,
      toc,
      tocHref: this.tocEntryHrefFor(navigator.timeline.locate(navigator.currentLocator)),
      locator: toEbookLocator(navigator.currentLocator),
      pagesLeftInChapter: this.pagesLeftInChapter,
      landedAt: landing ? 'requested' : 'start',
      // Asked of the navigator's own editor rather than copied from the library's
      // `fontSizeRangeConfig`: a second copy of those numbers drifts on an upgrade.
      fontSizeRange: navigator.preferencesEditor.fontSize.supportedRange,
    };
  }

  async setAppearance(appearance: EbookAppearance): Promise<void> {
    await this.navigator?.submitPreferences(toEpubPreferences(appearance));
  }

  async next(): Promise<void> {
    // At the last page Readium reports the same `false` it reports for a
    // locator it cannot find, and running out of book is not a failure.
    await this.turn(() => this.move((navigator, done) => navigator.goForward(true, done)));
  }

  async previous(): Promise<void> {
    await this.turn(() => this.move((navigator, done) => navigator.goBackward(true, done)));
  }

  async goTo(target: EbookLocator): Promise<void> {
    await this.turn(() => this.finishLanding(target));
  }

  async finishLanding(target: EbookLocator): Promise<void> {
    const locator = fromEbookLocator(target);
    const href = locator.href.split('#')[0];
    if (this.navigator && !this.navigator.publication.readingOrder.findWithHref(href)) {
      throw new Error(NOT_A_PLACE);
    }
    // Readium refuses a move while another is under way, answering at once rather than
    // queueing it. A link it follows itself is such a move and outlasts the page it
    // reports, so a Back straight after one would otherwise be refused.
    const deadline = Date.now() + BUSY_WAIT_MS;
    for (;;) {
      // A refusal comes back before `go` returns; a move that ran answers later.
      const answer = { hasReturned: false, atOnce: false };
      const arrived = this.move((navigator, done) => {
        navigator.go(locator, false, (ok) => {
          answer.atOnce = !answer.hasReturned;
          done(ok);
        });
        answer.hasReturned = true;
      });
      if (await arrived) return;
      if (!answer.atOnce || this.isDestroyed || Date.now() > deadline) {
        throw new Error(NOT_A_PLACE);
      }
      await new Promise((resolve) => setTimeout(resolve, BUSY_RETRY_MS));
    }
  }

  applyDecorations(decorations: EbookDecoration[]): void {
    this.decorations = decorations;
    const [washes, underlines] = partition(decorations, ({ style }) => style === 'wash');
    this.navigator?.applyDecorations(washes.map(toDecoration), DECORATION_GROUP);
    this.navigator?.applyDecorations(underlines.map(toDecoration), UNTAPPABLE_DECORATION_GROUP);
  }

  onDecorationActivated(listener: (id: string) => void): () => void {
    return this.decorationListeners.add(listener);
  }

  onSelectionChanged(listener: (selection: EbookSelection | null) => void): () => void {
    return this.selection.onChanged(listener);
  }

  clearSelection(): void {
    this.selection.clear();
  }

  startSelectionExtension(): void {
    this.selection.startExtension();
  }

  cancelSelectionExtension(): void {
    this.selection.cancelExtension();
  }

  onSelectionExtensionRefused(listener: () => void): () => void {
    return this.selection.onExtensionRefused(listener);
  }

  onLocatorChanged(listener: (locator: EbookLocator) => void): () => void {
    return this.locatorListeners.add(listener);
  }

  onLinkFollowed(listener: () => void): () => void {
    return this.linkListeners.add(listener);
  }

  onPageTurnRequested(listener: (direction: PageTurnDirection) => void): () => void {
    return this.pageTurnListeners.add(listener);
  }

  onTocEntryChanged(listener: (href: string | null) => void): () => void {
    return this.tocEntryListeners.add(listener);
  }

  onPagesLeftInChapterChanged(listener: (pages: number | null) => void): () => void {
    return this.pagesLeftInChapterListeners.add(listener);
  }

  onPageViewShown(listener: (shown: ShownPageView) => void): () => void {
    return this.pageViewListeners.add(listener);
  }

  async destroy(): Promise<void> {
    if (this.isDestroyed) return;
    this.isDestroyed = true;
    this.destruction.abort();

    const abandoned = this.navigator;
    this.navigator = undefined;
    if (abandoned) {
      // React has usually removed the host by now, and Readium hides a frame still
      // in a container by awaiting a reply the dead frame never sends: its observers
      // outlive it and its blobs are never revoked. A frame out of the page it just drops.
      this.wrapper?.querySelectorAll('iframe').forEach((frame) => frame.remove());
      // A destroy can hang for the same reason a load did; give it a moment,
      // then let it go.
      let timeout: ReturnType<typeof setTimeout> | undefined;
      await Promise.race([
        abandoned.destroy().catch(() => undefined),
        new Promise((resolve) => {
          timeout = setTimeout(resolve, DESTROY_TIMEOUT_MS);
        }),
      ]);
      clearTimeout(timeout);
    }
    this.wrapper?.remove();
    this.wrapper = undefined;
    this.selection.destroy();
    clearTimeout(this.relayoutTimer);
    this.frames.clear();
    this.locatorListeners.clear();
    this.pageTurnListeners.clear();
    this.tocEntryListeners.clear();
    this.pagesLeftInChapterListeners.clear();
    this.decorationListeners.clear();
    this.linkListeners.clear();
    this.pageViewListeners.clear();
  }

  /** The wrapper Readium's ResizeObserver may keep, and the container it draws into. */
  private mountContainer(): HTMLDivElement {
    // Readium's own ResizeObserver watches the container's parent for as long as
    // that parent lives, so the parent has to be ours to throw away.
    const wrapper = document.createElement('div');
    wrapper.style.position = 'relative';
    wrapper.style.height = '100%';
    this.wrapper = wrapper;

    const container = document.createElement('div');
    container.setAttribute(CONTAINER_MARKER, '');
    container.style.position = 'relative';
    container.style.height = '100%';
    container.style.margin = '0 auto';
    const frameStyle = document.createElement('style');
    frameStyle.textContent = FRAME_STYLE;
    container.appendChild(frameStyle);
    wrapper.appendChild(container);
    this.host.appendChild(wrapper);
    // A handle dragged past the edge of the book is let go of out here, where the
    // frame hears nothing: without this the press would never read as over.
    for (const type of ['pointerup', 'pointercancel'] as const) {
      this.host.ownerDocument.addEventListener(type, () => this.selection.pressEnded(), {
        capture: true,
        signal: this.destruction.signal,
      });
    }

    return container;
  }

  /**
   * Each reading-order resource under the URL its frame will be built around.
   *
   * Which resource a selection is in cannot be read off the frame it was made
   * in: the navigator loads every chapter from a blob URL, and the only thing
   * naming the original is the `<base href>` it writes into the document, which
   * is the resource's own URL. Asking the navigator where it currently is
   * instead would answer for the frame on screen rather than the one the
   * pointer went up in, and the two part company around a page turn.
   */
  private mapResources(publication: Publication): void {
    for (const link of publication.readingOrder.items) {
      const url = link.toURL(publication.baseURL);
      if (url) this.resources.set(url, { href: link.href, type: link.type ?? '' });
    }
  }

  private async publicationFrom(manifestUrl: string, signal?: AbortSignal): Promise<Publication> {
    const response = await fetch(manifestUrl, { signal });
    if (!response.ok) throw new PublicationUnavailableError();

    const manifest = await response
      .json()
      .then((payload: unknown) => Manifest.deserialize(payload))
      .catch(() => null);
    if (!manifest) throw new PublicationUnavailableError();

    // The self link is the publication's base URL, which Readium injects as
    // `<base href>` into every chapter, so the book's own relative URLs are ours.
    manifest.setSelfLink(manifestUrl);
    return new Publication({ manifest, fetcher: sanitizingFetcher(manifestUrl) });
  }

  private navigatorListeners(): EpubNavigatorListeners {
    return {
      // Readium types this as `Window`, but reports late: the frame or the reader may be gone.
      frameLoaded: (frame: Window | null) => {
        if (!frame || this.isDestroyed) return;
        // Before the tracker, which asks it about the tap it is being handed.
        this.gestures.watch(frame);
        this.selection.watch(frame);
        const isScrolled = this.navigator?.layout === Layout.scrolled;
        for (const type of isScrolled ? SCROLLED_GESTURES : PAGED_GESTURES) {
          frame.addEventListener(type, () => (this.isMoveAsked = true), {
            capture: true,
            passive: true,
            signal: this.destruction.signal,
          });
        }
        // Readium follows the link itself and says nothing of it, so the click is only watched.
        frame.addEventListener(
          'click',
          (event) => {
            // Readium answers a click over a selection as the end of the selection, not a link.
            if (!frame.getSelection()?.isCollapsed) return;
            if (!followsALinkInTheBook(event.target)) return;
            this.isMoveAsked = true;
            this.linkListeners.notify();
          },
          { capture: true, signal: this.destruction.signal }
        );
        const resource = this.resources.get(frame.document.baseURI);
        if (!resource) return;
        this.frames.set(resource.href, frame);
        this.watchLayout(frame, resource.href);
      },
      positionChanged: (locator) => {
        this.locatorListeners.notify(toEbookLocator(locator));
        this.reportPagesLeftInChapter(locator);
        // A position reported mid-relayout is measured with the rest of it.
        if (this.relayoutTimer === undefined) this.reportPageView(locator);
      },
      viewportChanged: () => {},
      timelineItemChanged: (item) => this.tocEntryListeners.notify(this.tocEntryHrefFor(item)),
      // Claimed so Readium's own quarter-screen pager does not turn pages
      // behind the UI's back.
      tap: () => true,
      click: () => true,
      zoom: () => {},
      miscPointer: () => {},
      scroll: () => {},
      customEvent: () => {},
      handleLocator: () => false,
      // Ignored in favour of the selection tracker: this one reports the words and a
      // rectangle, and says nothing about where in the book they are.
      textSelected: () => {},
      contentProtection: () => {},
      contextMenu: () => {},
      peripheral: (event) => {
        if (event.type === 'next_page') this.pageTurnListeners.notify('next');
        if (event.type === 'previous_page') this.pageTurnListeners.notify('previous');
      },
    };
  }

  /** Most places in a book have no contents entry of their own; `tocEntryFor`
   * walks back to the nearest one that covers them. */
  private tocEntryHrefFor(item: TimelineItem | undefined): string | null {
    const navigator = this.navigator;
    if (!navigator || !item) return null;
    return navigator.timeline.tocEntryFor(item)?.link.href ?? null;
  }

  /**
   * Measures the chapter again once a relayout Readium did not report has landed.
   *
   * Readium reports a position when the page moves, and a resize usually moves
   * it, but the new column widths and fonts it applies land on the frame's root
   * a tick later, and nothing promises a report after them.
   */
  private watchLayout(frame: Window, href: string): void {
    const remeasure = () => {
      // Mid-swipe the page is dragged aside; letting go restyles the root again.
      if (frame.document.documentElement.style.transform) return;
      if (this.navigator?.currentLocator.href === href) this.reportPageViewOnceSettled();
      frame.requestAnimationFrame(() => {
        const locator = this.navigator?.currentLocator;
        if (locator?.href === href) this.reportPagesLeftInChapter(locator);
      });
    };
    frame.addEventListener('resize', remeasure, { signal: this.destruction.signal });
    const restyled = new MutationObserver(remeasure);
    restyled.observe(frame.document.documentElement, { attributeFilter: ['style'] });
    this.destruction.signal.addEventListener('abort', () => restyled.disconnect(), { once: true });
  }

  /** Tells the listeners, when the number of pages left has changed. */
  private reportPagesLeftInChapter(locator: Locator): void {
    const pages = this.pagesLeftInChapterAt(locator);
    if (pages === this.pagesLeftInChapter) return;
    this.pagesLeftInChapter = pages;
    this.pagesLeftInChapterListeners.notify(pages);
  }

  /** One report for a relayout, which Readium lands as a resize and a restyle a few ms apart. */
  private reportPageViewOnceSettled(): void {
    clearTimeout(this.relayoutTimer);
    this.relayoutTimer = setTimeout(() => {
      this.relayoutTimer = undefined;
      const locator = this.navigator?.currentLocator;
      if (locator) this.reportPageView(locator);
    }, RELAYOUT_SETTLE_MS);
  }

  /** Readium reports one page several times: a Page View is new only if its text or layout is. */
  private reportPageView(locator: Locator): void {
    const shown = this.pageViewAt(locator);
    if (isEqual(shown, this.shownPageView)) return;
    const isPageTurn = this.isMoveAsked && !isRelayout(this.shownPageView, shown);
    this.isMoveAsked = false;
    this.shownPageView = shown;
    this.pageViewListeners.notify({ pageView: shown?.pageView ?? null, isPageTurn });
  }

  // Fixed layout scales a frame per page and is not measured: it reports nothing on screen.
  private pageViewAt(locator: Locator): MeasuredPageView | null {
    if (this.navigator?.layout === Layout.fixed) return null;
    const frame = this.frames.get(locator.href);
    const resource = frame && this.resources.get(frame.document.baseURI);
    if (!frame || !resource) return null;
    const pageView = pageViewIn(frame, resource);
    return pageView && { pageView, layout: layoutOf(frame) };
  }

  /** Asked when the navigator reports a position, which it does once the page has settled. */
  private pagesLeftInChapterAt(locator: Locator): number | null {
    const frame = this.frames.get(locator.href);
    if (!frame) return null;
    const layout = resourceLayoutIn(frame, tocEntryIdsIn(this.toc, locator.href));
    return pagesLeftInChapterAt(locator, layout, this.chapterStarts, this.positions);
  }

  /** A move the reader asked for, which counts as a page turn if it shows another page. */
  private async turn(move: () => Promise<unknown>): Promise<void> {
    this.isMoveAsked = true;
    await move();
    // Readium reports a page in the same chapter before the move is over, so a move
    // still unreported there showed nothing new, and a later reflow is not its turn.
    const isSettled = this.relayoutTimer === undefined;
    const isInShownChapter =
      this.navigator?.currentLocator.href === this.shownPageView?.pageView.start.href;
    if (isSettled && isInShownChapter) this.isMoveAsked = false;
  }

  private move(
    command: (navigator: EpubNavigator, done: (ok: boolean) => void) => void
  ): Promise<boolean> {
    const navigator = this.navigator;
    // A reader with no book has nowhere to go, which is not the same answer as
    // a book without the place asked for.
    if (!navigator) return Promise.resolve(true);
    return new Promise((resolve) => command(navigator, resolve));
  }

  /** The caller's signal and this reader's own destruction, as one. */
  private until(signal?: AbortSignal): AbortSignal {
    if (!signal) return this.destruction.signal;
    return AbortSignal.any([signal, this.destruction.signal]);
  }

  private async checkpoint(signal?: AbortSignal): Promise<void> {
    if (!signal?.aborted && !this.isDestroyed) return;
    await this.destroy();
    throw signal?.reason ?? new DOMException('Aborted', 'AbortError');
  }
}
