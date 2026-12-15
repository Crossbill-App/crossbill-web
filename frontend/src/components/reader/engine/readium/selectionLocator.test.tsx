import {
  selectionLocator,
  type EbookResource,
} from '@/components/reader/engine/readium/selectionLocator.ts';
import { rangeFromTo, rangeOver } from '@tests/harness/textSelection';
import { expect, test } from 'vitest';

/** A chapter as an EPUB ships one: XHTML, indented, some of it under an id. */
const A_CHAPTER = `<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
  <head><title>On Attention</title></head>
  <body>
    <h1>On Attention</h1>
    <section id="first">
      <p>Attention is the rarest and purest form of generosity.</p>
      <p>The same words, <em>emphasised</em>, and then some more of them.</p>
    </section>
    <section>
      <p>Attention is the rarest and purest form of generosity.</p>
    </section>
  </body>
</html>`;

const CHAPTER: EbookResource = {
  href: 'resources/OEBPS/chapter1.xhtml',
  type: 'application/xhtml+xml',
};

const chapter = () => new DOMParser().parseFromString(A_CHAPTER, 'application/xhtml+xml');

test('a selection is the words, the element holding them, and the text either side', () => {
  const doc = chapter();

  const locator = selectionLocator(rangeOver(doc, 'rarest and purest'), CHAPTER);

  expect(locator?.href).toBe('resources/OEBPS/chapter1.xhtml');
  expect(locator?.type).toBe('application/xhtml+xml');
  expect(locator?.locations.cssSelector).toBe('#first > p:nth-child(1)');
  expect(locator?.text?.highlight).toBe('rarest and purest');
  expect(locator?.text?.before).toBe('On Attention Attention is the ');
  expect(locator?.text?.after).toBe(' form of generosity. The same words, emp');
});

test('the selector reaches the element the words are actually in', () => {
  const doc = chapter();

  const first = selectionLocator(rangeOver(doc, 'rarest and purest', 1), CHAPTER);
  const second = selectionLocator(rangeOver(doc, 'rarest and purest', 2), CHAPTER);

  // The same words twice in the chapter, told apart by where they are.
  expect(second?.locations.cssSelector).toBe('body > section:nth-child(3) > p:nth-child(1)');
  const found = doc.querySelector(second?.locations.cssSelector ?? '');
  expect(found).not.toBeNull();
  expect(found).not.toBe(doc.querySelector(first?.locations.cssSelector ?? ''));
  expect(found?.textContent).toContain('rarest and purest');
});

test('the text either side is bounded, and carries none of the markup indentation', () => {
  const doc = chapter();

  const locator = selectionLocator(rangeOver(doc, 'rarest and purest', 2), CHAPTER);

  expect(locator?.text?.before).toHaveLength(40);
  expect(locator?.text?.before?.endsWith('Attention is the ')).toBe(true);
  // What is left of the chapter after the second occurrence is shorter than the bound.
  expect(locator?.text?.after).toBe(' form of generosity.');
  expect(locator?.text?.before).not.toMatch(/\s\s|\n/);
});

test('a selection inside an inline element names that element', () => {
  const doc = chapter();

  const locator = selectionLocator(rangeOver(doc, 'emphasised'), CHAPTER);

  expect(locator?.locations.cssSelector).toBe('#first > p:nth-child(2) > em:nth-child(1)');
});

test('a selection across two paragraphs names what holds them both', () => {
  const doc = chapter();

  const locator = selectionLocator(rangeFromTo(doc, 'purest form', 'The same words'), CHAPTER);

  expect(locator?.locations.cssSelector).toBe('#first');
  expect(locator?.text?.highlight).toBe('purest form of generosity. The same words');
});

test('a zero-width no-break space inside a word does not split it', () => {
  const doc = new DOMParser().parseFromString(
    `<html xmlns="http://www.w3.org/1999/xhtml"><body><p>An ex\uFEFFample word.</p></body></html>`,
    'application/xhtml+xml'
  );

  const locator = selectionLocator(rangeOver(doc, 'ex\uFEFFample'), CHAPTER);

  expect(locator?.text?.highlight).toBe('example');
});

test('whitespace the reader dragged over joins the context rather than the quote', () => {
  const doc = chapter();

  const locator = selectionLocator(rangeOver(doc, ' rarest and purest '), CHAPTER);

  expect(locator?.text?.highlight).toBe('rarest and purest');
  // Still abutting the quote, which is what tells a match from a lookalike.
  expect(locator?.text?.before).toBe('On Attention Attention is the ');
  expect(locator?.text?.after).toBe(' form of generosity. The same words, emp');
});

test('a caret, and a drag that landed between two words, select nothing', () => {
  const doc = chapter();
  const caret = rangeOver(doc, 'rarest');
  caret.collapse(true);

  expect(selectionLocator(caret, CHAPTER)).toBeNull();
  expect(selectionLocator(rangeOver(doc, ' '), CHAPTER)).toBeNull();
});
