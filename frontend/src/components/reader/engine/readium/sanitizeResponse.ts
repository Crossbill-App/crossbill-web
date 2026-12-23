/**
 * Strips a publication's own JavaScript before Readium ever frames it.
 *
 * Readium frames each chapter as a same-origin `blob:` document with
 * `allow-same-origin allow-scripts`, so a `<script>` in a book would run as the
 * signed-in user. `script-src blob:` keeps Readium's own injected scripts —
 * they are `blob:` URLs — and nothing else; removing `allow-scripts` would kill
 * those injectables too.
 */
import { HttpFetcher, type Fetcher, type MediaType } from '@readium/shared';

// `child-src`/`object-src` are closed because a nested browsing context loaded
// from the API origin would be a fresh same-origin document carrying no policy.
const CONTENT_POLICY = ['script-src blob:', "object-src 'none'", "child-src 'none'"].join('; ');

const isEventHandler = (name: string) => name.toLowerCase().startsWith('on');

const isJavascriptUrl = (value: string) => /^\s*javascript:/i.test(value);

const disarm = (doc: Document): void => {
  doc.querySelectorAll('script, iframe').forEach((element) => element.remove());

  // A declarative refresh resolves against the base Readium injects and lands
  // the frame on a plain API response: no blob, no policy, never sanitised.
  doc.querySelectorAll('meta').forEach((meta) => {
    const pragma = meta.getAttribute('http-equiv')?.trim().toLowerCase();
    if (pragma === 'refresh') meta.remove();
  });

  doc.querySelectorAll('*').forEach((element) => {
    for (const attribute of Array.from(element.attributes)) {
      const isUrlAttribute = attribute.name === 'href' || attribute.name === 'src';
      if (isEventHandler(attribute.name) || (isUrlAttribute && isJavascriptUrl(attribute.value))) {
        element.removeAttribute(attribute.name);
      }
    }
  });
};

// A browser renders malformed XHTML up to the error, scripts included, so it
// cannot pass through raw; the HTML parser recovers from anything.
const parse = (text: string, parserType: DOMParserSupportedType): Document => {
  const parser = new DOMParser();
  const doc = parser.parseFromString(text, parserType);
  const failed = parserType === 'application/xhtml+xml' && doc.querySelector('parsererror');
  return failed ? parser.parseFromString(text, 'text/html') : doc;
};

// XHTML, unlike the HTML parser, does not invent a head the book left out, and
// leaves one written after the body there, where a policy would come too late.
const leadingHeadOf = (doc: Document): HTMLHeadElement => {
  const head = (doc.head as HTMLHeadElement | null) ?? doc.createElement('head');
  doc.documentElement.prepend(head);
  return head;
};

// What precedes the root can undo the rest. `XMLSerializer` writes a DOCTYPE's
// identifiers unescaped, so one holding `">` would let markup after it into the
// document, and WebKit runs an `xml-stylesheet` whose XSLT rewrites the page.
const resetProlog = (doc: Document): void => {
  Array.from(doc.childNodes)
    .filter((node) => node !== doc.documentElement)
    .forEach((node) => node.remove());
  doc.prepend(doc.implementation.createDocumentType('html', '', ''));
};

const sanitize = (text: string, parserType: DOMParserSupportedType): string => {
  const doc = parse(text, parserType);
  disarm(doc);
  resetProlog(doc);

  const meta = doc.createElement('meta');
  meta.setAttribute('http-equiv', 'Content-Security-Policy');
  meta.setAttribute('content', CONTENT_POLICY);
  leadingHeadOf(doc).prepend(meta);

  return new XMLSerializer().serializeToString(doc);
};

/**
 * Returns the response with any markup document in it disarmed; anything else untouched.
 *
 * `mediaType` is the manifest's, because Readium frames a document by that one and
 * never reads the `Content-Type`: going by the header would let a book whose two
 * types differ through unsanitised.
 */
export const sanitizeResponse = async (
  response: Response,
  mediaType: MediaType
): Promise<Response> => {
  if (!response.ok || !mediaType.isHTML) return response;

  const parserType = mediaType.essence as DOMParserSupportedType;
  return new Response(sanitize(await response.text(), parserType), {
    status: response.status,
    statusText: response.statusText,
    headers: response.headers,
  });
};

/** Fetches a publication's files for Readium, every markup document in them disarmed. */
export const sanitizingFetcher = (baseUrl: string): Fetcher => ({
  links: () => [],
  get: (link) =>
    new HttpFetcher(
      async (input, init) => sanitizeResponse(await fetch(input, init), link.mediaType),
      baseUrl
    ).get(link),
  close: () => {},
});
