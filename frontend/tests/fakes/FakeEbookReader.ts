import type {
  EbookAppearance,
  EbookDecoration,
  EbookLocator,
  EbookPageText,
  EbookReader,
  EbookSelection,
  OpenEbookOptions,
  OpenedEbook,
  PageTurnDirection,
  ShownPageView,
} from '@/components/reader/engine/EbookReader.ts';

/** A place in the two-chapter book the other fixtures describe: 0% into it on page 1, 50% on page 2. */
export const aFakeLocator = (position: number): EbookLocator => ({
  href: `resources/OEBPS/chapter${position}.xhtml`,
  type: 'application/xhtml+xml',
  locations: { position, totalProgression: (position - 1) / 2 },
});

/** A Page View of the first chapter, told from the others by its number. */
export const aFakePageView = (page: number): EbookPageText => {
  const quoting = (highlight: string): EbookLocator => ({
    href: 'resources/OEBPS/chapter1.xhtml',
    type: 'application/xhtml+xml',
    locations: { cssSelector: `body > p:nth-child(${page})` },
    text: { highlight },
  });
  return { start: quoting(`Page ${page} opens`), end: quoting(`page ${page} closes`) };
};

/** An `EbookReader` whose open the test settles and whose events the test fires. */
export class FakeEbookReader implements EbookReader {
  readonly openedWith: {
    manifestUrl: string;
    appearance: EbookAppearance;
    initialLocator?: EbookLocator;
  }[] = [];
  readonly appearances: EbookAppearance[] = [];
  readonly goToCalls: EbookLocator[] = [];
  /** One entry per call, so a test can assert on the set and on how often it was submitted. */
  readonly decorations: EbookDecoration[][] = [];
  /** What every `goTo` returns, so a test can hold one pending. */
  goToOutcome: Promise<void> = Promise.resolve();
  nextCalls = 0;
  previousCalls = 0;
  clearSelectionCalls = 0;
  startSelectionExtensionCalls = 0;
  cancelSelectionExtensionCalls = 0;
  destroyed = false;

  private readonly extensionRefusedListeners = new Set<() => void>();
  private readonly locatorListeners = new Set<(locator: EbookLocator) => void>();
  private readonly pageTurnListeners = new Set<(direction: PageTurnDirection) => void>();
  private readonly tocEntryListeners = new Set<(href: string | null) => void>();
  private readonly pagesLeftInChapterListeners = new Set<(pages: number | null) => void>();
  private readonly decorationListeners = new Set<(id: string) => void>();
  private readonly linkListeners = new Set<() => void>();
  private readonly selectionListeners = new Set<(selection: EbookSelection | null) => void>();
  private readonly pageViewListeners = new Set<(shown: ShownPageView) => void>();
  private settle: ((opened: OpenedEbook) => void) | undefined;
  private refuse: ((reason: Error) => void) | undefined;
  private isOpened = false;

  async open(
    manifestUrl: string,
    { appearance, initialLocator, signal }: OpenEbookOptions
  ): Promise<OpenedEbook> {
    signal?.throwIfAborted();
    if (this.isOpened) throw new Error('A reader opens one book; build another one.');
    this.isOpened = true;
    this.openedWith.push({ manifestUrl, appearance, initialLocator });
    return await new Promise<OpenedEbook>((resolve, reject) => {
      this.settle = resolve;
      this.refuse = reject;
      // The interface's contract, and the only way a boot watchdog can reach an
      // open that is going nowhere.
      signal?.addEventListener('abort', () => reject(signal.reason), { once: true });
    });
  }

  resolveOpen(opened: Partial<OpenedEbook> = {}): void {
    this.settle?.({
      pageCount: 2,
      toc: [],
      tocHref: null,
      locator: aFakeLocator(1),
      pagesLeftInChapter: null,
      landedAt: 'start',
      // Deliberately not the engine's own [0.7, 4], so a test about the
      // stepper's limits proves the range crossed the seam.
      fontSizeRange: [0.6, 2],
      ...opened,
    });
  }

  /** The engine refusing to open the book, as a navigator given a bad place does. */
  rejectOpen(reason = new Error('The book would not open.')): void {
    this.refuse?.(reason);
  }

  requestPageTurn(direction: PageTurnDirection): void {
    for (const listener of [...this.pageTurnListeners]) listener(direction);
  }

  reportLocator(locator: EbookLocator): void {
    for (const listener of [...this.locatorListeners]) listener(locator);
  }

  reportTocEntry(href: string | null): void {
    for (const listener of [...this.tocEntryListeners]) listener(href);
  }

  reportPagesLeftInChapter(pages: number | null): void {
    for (const listener of [...this.pagesLeftInChapterListeners]) listener(pages);
  }

  /** A link in the book followed to wherever it points, as the engine reports it: first the link, then the move. */
  followLink(destination: EbookLocator): void {
    for (const listener of [...this.linkListeners]) listener();
    this.reportLocator(destination);
  }

  showPageView(pageView: EbookPageText | null, { isPageTurn = true } = {}): void {
    for (const listener of [...this.pageViewListeners]) listener({ pageView, isPageTurn });
  }

  activateDecoration(id: string): void {
    for (const listener of [...this.decorationListeners]) listener(id);
  }

  select(selection: EbookSelection | null): void {
    for (const listener of [...this.selectionListeners]) listener(selection);
  }

  setAppearance(appearance: EbookAppearance): Promise<void> {
    this.appearances.push(appearance);
    return Promise.resolve();
  }

  next(): Promise<void> {
    this.nextCalls += 1;
    return Promise.resolve();
  }

  previous(): Promise<void> {
    this.previousCalls += 1;
    return Promise.resolve();
  }

  goTo(locator: EbookLocator): Promise<void> {
    this.goToCalls.push(locator);
    return this.goToOutcome;
  }

  finishLanding(locator: EbookLocator): Promise<void> {
    return this.goTo(locator);
  }

  applyDecorations(decorations: EbookDecoration[]): void {
    this.decorations.push(decorations);
  }

  onDecorationActivated(listener: (id: string) => void): () => void {
    this.decorationListeners.add(listener);
    return () => this.decorationListeners.delete(listener);
  }

  onSelectionChanged(listener: (selection: EbookSelection | null) => void): () => void {
    this.selectionListeners.add(listener);
    return () => this.selectionListeners.delete(listener);
  }

  clearSelection(): void {
    this.clearSelectionCalls += 1;
    this.select(null);
  }

  /** Lets the selection go, as the engine does when an extension starts. */
  startSelectionExtension(): void {
    this.startSelectionExtensionCalls += 1;
    this.select(null);
  }

  cancelSelectionExtension(): void {
    this.cancelSelectionExtensionCalls += 1;
  }

  onSelectionExtensionRefused(listener: () => void): () => void {
    this.extensionRefusedListeners.add(listener);
    return () => this.extensionRefusedListeners.delete(listener);
  }

  /** A tap the engine could not extend the selection with. */
  refuseSelectionExtension(): void {
    for (const listener of [...this.extensionRefusedListeners]) listener();
  }

  onLocatorChanged(listener: (locator: EbookLocator) => void): () => void {
    this.locatorListeners.add(listener);
    return () => this.locatorListeners.delete(listener);
  }

  onLinkFollowed(listener: () => void): () => void {
    this.linkListeners.add(listener);
    return () => this.linkListeners.delete(listener);
  }

  onPageTurnRequested(listener: (direction: PageTurnDirection) => void): () => void {
    this.pageTurnListeners.add(listener);
    return () => this.pageTurnListeners.delete(listener);
  }

  onTocEntryChanged(listener: (href: string | null) => void): () => void {
    this.tocEntryListeners.add(listener);
    return () => this.tocEntryListeners.delete(listener);
  }

  onPagesLeftInChapterChanged(listener: (pages: number | null) => void): () => void {
    this.pagesLeftInChapterListeners.add(listener);
    return () => this.pagesLeftInChapterListeners.delete(listener);
  }

  onPageViewShown(listener: (shown: ShownPageView) => void): () => void {
    this.pageViewListeners.add(listener);
    return () => this.pageViewListeners.delete(listener);
  }

  destroy(): Promise<void> {
    this.destroyed = true;
    return Promise.resolve();
  }
}
