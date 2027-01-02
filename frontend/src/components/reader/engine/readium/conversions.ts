import type {
  EbookAppearance,
  EbookDecoration,
  EbookDecorationStyle,
  EbookLocator,
  EbookTocEntry,
  EbookTypeface,
} from '@/components/reader/engine/EbookReader.ts';
import {
  DecorationStyleType,
  EpubPreferences,
  TextAlignment,
  type BuiltinDecorationStyle,
  type Decoration,
  type IKeyboardPeripheralsConfig,
} from '@readium/navigator';
import { Locator, LocatorLocations, LocatorText, type Link } from '@readium/shared';

/** ArrowRight and ArrowLeft, by the legacy key codes Readium's matcher compares. */
export const PAGE_TURN_KEYS: IKeyboardPeripheralsConfig = [
  { type: 'next_page', keyCombos: [{ keyCode: 39, suppressOnInteractiveElement: true }] },
  { type: 'previous_page', keyCombos: [{ keyCode: 37, suppressOnInteractiveElement: true }] },
];

// Readium CSS's own stacks, each ending in a generic family so a device without
// the first choice still gets the right kind. Spelled out rather than named by
// their `var(--RS__…)`: Readium sizes the column by measuring this value on a
// canvas, which rejects a `var()` and measures in its 10px default instead.
const OLD_STYLE =
  "'Iowan Old Style', Sitka, 'Sitka Text', Palatino, 'Book Antiqua', 'URW Palladio L', P052, serif";
const SANS =
  "-ui-sans-serif, -apple-system, system-ui, BlinkMacSystemFont, 'Segoe UI Variable', 'Segoe UI', Inter, Roboto, 'Helvetica Neue', 'Arial Nova', 'Liberation Sans', Arial, sans-serif";

const FONT_FAMILIES: Record<EbookTypeface, string> = {
  oldStyle: OLD_STYLE,
  modern:
    "Athelas, Constantia, Charter, 'Bitstream Charter', Cambria, 'Georgia Pro', Georgia, serif",
  sans: SANS,
  humanist:
    "Seravek, Calibri, 'Gill Sans Nova', Roboto, Ubuntu, 'DejaVu Sans', source-sans-pro, sans-serif",
  // The faces the app ships, declared in each frame by `bundledFonts.ts`.
  libron: `"Libron", ${OLD_STYLE}`,
  openDyslexic: `"OpenDyslexic", ${SANS}`,
};

const TEXT_ALIGNMENTS: Record<NonNullable<EbookAppearance['textAlign']>, TextAlignment> = {
  start: TextAlignment.start,
  justify: TextAlignment.justify,
};

// Nine of `EpubPreferences`' forty-odd fields: every one set here is one the
// reader can no longer inherit from the book. `null` rather than omitted,
// because the navigator merges and skips `undefined`, so an omission is no reset.
export const toEpubPreferences = (appearance: EbookAppearance): EpubPreferences =>
  new EpubPreferences({
    fontSize: appearance.fontSize,
    fontFamily: appearance.typeface === null ? null : FONT_FAMILIES[appearance.typeface],
    lineHeight: appearance.lineHeight,
    paragraphSpacing: appearance.paragraphSpacing,
    paragraphIndent: appearance.paragraphIndent,
    textAlign: appearance.textAlign === null ? null : TEXT_ALIGNMENTS[appearance.textAlign],
    hyphens: appearance.hyphens,
    columnCount: appearance.columnCount,
    backgroundColor: appearance.pageBackgroundColor,
    textColor: appearance.pageTextColor,
  });

export const toEbookLocator = (locator: Locator): EbookLocator => ({
  href: locator.href,
  type: locator.type,
  title: locator.title,
  locations: {
    position: locator.locations.position,
    progression: locator.locations.progression,
    totalProgression: locator.locations.totalProgression,
    fragments: locator.locations.fragments,
  },
});

// Built rather than deserialized: `Locator.deserialize` refuses a locator
// whose media type is empty, which is what a contents entry usually carries.
export const fromEbookLocator = (locator: EbookLocator): Locator => {
  const { cssSelector, ...locations } = locator.locations;
  return new Locator({
    href: locator.href,
    type: locator.type,
    title: locator.title,
    // Spelled twice: a jump reads the `otherLocations` map, but a decoration reaches its
    // frame as a structured clone, whose Map fails the library's `instanceof` check.
    locations: Object.assign(
      new LocatorLocations({
        ...locations,
        otherLocations: cssSelector ? new Map([['cssSelector', cssSelector]]) : undefined,
      }),
      cssSelector ? { cssSelector } : {}
    ),
    text: locator.text && new LocatorText(locator.text),
  });
};

// Hand-rolled rather than MUI's `alpha`, which agrees with it on every colour
// the seam admits: the engine speaks Readium and lodash, not the UI toolkit.
export const toRgba = (colorCode: string, opacity: number): string => {
  const hex = colorCode.replace('#', '');
  const channels = [0, 2, 4].map((offset) => parseInt(hex.slice(offset, offset + 2), 16));
  return `rgba(${channels.join(', ')}, ${opacity})`;
};

const DECORATION_STYLES: Record<EbookDecorationStyle, BuiltinDecorationStyle> = {
  wash: { type: DecorationStyleType.Highlight },
  // Thicker than a link's own underline, which the words may also carry.
  underline: { type: DecorationStyleType.Underline, thickness: 3 },
};

export const toDecoration = (decoration: EbookDecoration): Decoration => ({
  id: decoration.id,
  locator: fromEbookLocator(decoration.locator),
  style: {
    ...DECORATION_STYLES[decoration.style],
    tint: toRgba(decoration.colorCode, decoration.opacity),
    // Readium's contrast pass darkens a tint to 3:1 against the page, which for
    // a wash the text sits on drives it towards 1:1 against the words instead.
    enforceContrast: false,
  },
});

export const tocEntriesFrom = (links: Link[]): EbookTocEntry[] =>
  links.map((link) => ({
    href: link.href,
    type: link.type ?? '',
    title: link.title ?? '',
    children: tocEntriesFrom(link.children?.items ?? []),
  }));
