import { LabelableColor, type GlobalHighlightLabel } from '@/api/generated/model';
import { http, HttpResponse } from 'msw';
import { KOREADER_COLOR_CODE } from '../fixtures/book';

type GlobalLabels = Partial<Record<LabelableColor, string>>;

interface Recorded {
  url: string;
  body: unknown;
}

const colorCodeOf = (color: LabelableColor): string =>
  color in KOREADER_COLOR_CODE
    ? KOREADER_COLOR_CODE[color as keyof typeof KOREADER_COLOR_CODE]
    : '#6B7280';

const listed = (labels: GlobalLabels): GlobalHighlightLabel[] =>
  Object.values(LabelableColor).map((color) => ({
    color,
    color_code: colorCodeOf(color),
    label: labels[color] ?? null,
  }));

/** The nine colours with no global label: what Settings lists by default. */
export const unnamedGlobalHighlightLabels = http.get('/api/v1/highlight-labels', () =>
  HttpResponse.json({ items: listed({}) })
);

/**
 * The global label endpoints over mutable state: a PUT or DELETE changes what
 * the next GET lists, so a saved name genuinely round-trips.
 *
 * `relabels` records every write in order; a clear has no body.
 */
export function globalHighlightLabelApi(initial: GlobalLabels = {}) {
  const state: { labels: GlobalLabels } = { labels: { ...initial } };
  const relabels: Recorded[] = [];

  const handlers = [
    http.get('/api/v1/highlight-labels', () => HttpResponse.json({ items: listed(state.labels) })),
    http.put('/api/v1/highlight-labels/:color', async ({ params, request }) => {
      const body = (await request.json()) as { label: string };
      const color = params.color as LabelableColor;
      relabels.push({ url: new URL(request.url).pathname, body });
      state.labels = { ...state.labels, [color]: body.label };
      return HttpResponse.json({ color, label: body.label });
    }),
    http.delete('/api/v1/highlight-labels/:color', ({ params, request }) => {
      relabels.push({ url: new URL(request.url).pathname, body: null });
      state.labels = { ...state.labels, [params.color as LabelableColor]: undefined };
      return new HttpResponse(null, { status: 204 });
    }),
  ];

  return { handlers, state, relabels };
}
