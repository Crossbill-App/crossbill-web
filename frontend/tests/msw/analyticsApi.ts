import type { AnalyticsConsentResponse, AnalyticsEventRequest } from '@/api/generated/model';
import { http, HttpResponse } from 'msw';

/**
 * The analytics endpoints over mutable state; every posted Analytics Event is
 * kept, in order, even when `recordingFails` answers 500.
 */
export function analyticsApi(
  initial: AnalyticsConsentResponse = { granted_at: null },
  { recordingFails = false } = {}
) {
  const state: {
    consent: AnalyticsConsentResponse;
    consentReads: number;
    events: AnalyticsEventRequest[];
  } = { consent: initial, consentReads: 0, events: [] };

  const handlers = [
    http.get('/api/v1/analytics/consent', () => {
      state.consentReads += 1;
      return HttpResponse.json(state.consent);
    }),
    http.put('/api/v1/analytics/consent', () => {
      state.consent = { granted_at: state.consent.granted_at ?? new Date().toISOString() };
      return HttpResponse.json(state.consent);
    }),
    http.delete('/api/v1/analytics/consent', () => {
      state.consent = { granted_at: null };
      return new HttpResponse(null, { status: 204 });
    }),
    http.post('/api/v1/analytics/events', async ({ request }) => {
      state.events.push((await request.json()) as AnalyticsEventRequest);
      return new HttpResponse(null, { status: recordingFails ? 500 : 204 });
    }),
  ];

  return { handlers, state };
}
