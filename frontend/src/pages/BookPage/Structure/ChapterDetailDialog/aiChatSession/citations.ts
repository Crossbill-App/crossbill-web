import type { SendChatMessageResponse } from '@/api/generated/model';
import { rowLinkProps } from '@/components/search/globalSearchRows.ts';
import { linkOptions } from '@tanstack/react-router';

export type CitedSource = SendChatMessageResponse['sources'][number];

const SOURCE_HREF = '#source-';

/** Replaces each marker that names one of the sources, whose number is its place among them. */
const replaceMarkers = (
  markdown: string,
  sources: CitedSource[],
  replacement: (number: number, before: string) => string
) =>
  markdown.replace(/(!|[ \t]*)\[(s\d+)\]/g, (marker: string, before: string, id: string) => {
    const index = sources.findIndex((source) => source.id === id);
    return index === -1 ? marker : replacement(index + 1, before);
  });

/** The markdown with each marker as a link that `citedNumber` recognises. */
export const withNumberedCitations = (markdown: string, sources: CitedSource[]) =>
  replaceMarkers(markdown, sources, (number, before) => {
    // Unescaped, an exclamation mark would make the link an image.
    const text = before === '!' ? '\\!' : before;
    return `${text}[${number}](${SOURCE_HREF}${number})`;
  });

export const withoutCitations = (markdown: string, sources: CitedSource[]) =>
  replaceMarkers(markdown, sources, (_number, before) => before.trimEnd());

export const citedNumber = (href: string | undefined) =>
  href?.startsWith(SOURCE_HREF) ? Number(href.slice(SOURCE_HREF.length)) : null;

/** Where the source opens; a note linked to no book has no view. */
export const sourceLinkProps = (source: CitedSource) => {
  if (!source.book) return null;
  const bookId = source.book.id;
  switch (source.kind) {
    case 'highlight':
      return rowLinkProps({ type: 'highlight', bookId, id: source.highlight_id });
    case 'note':
      return rowLinkProps({ type: 'note', bookId, id: source.note_id });
    case 'digest':
      return rowLinkProps({ type: 'chapterDigest', bookId, id: source.chapter_id });
    case 'book_text':
      return linkOptions({
        to: '/book/$bookId/read',
        params: { bookId: String(bookId) },
        search: { startXpoint: source.start_xpoint, endXpoint: source.end_xpoint },
      });
  }
};

export const sourceTitle = (source: CitedSource) =>
  source.kind === 'note' ? source.title : source.chapter_name;
