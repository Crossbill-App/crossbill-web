import type { AnalyticsConsentResponse } from '@/api/generated/model';
import { http, HttpResponse } from 'msw';

/**
 * The Analytics Consent endpoints over mutable state: a PUT or DELETE changes
 * what the next GET answers.
 */
export function analyticsApi(initial: AnalyticsConsentResponse = { granted_at: null }) {
  const state: { consent: AnalyticsConsentResponse } = { consent: initial };

  const handlers = [
    http.get('/api/v1/analytics/consent', () => HttpResponse.json(state.consent)),
    http.put('/api/v1/analytics/consent', () => {
      state.consent = { granted_at: state.consent.granted_at ?? new Date().toISOString() };
      return HttpResponse.json(state.consent);
    }),
    http.delete('/api/v1/analytics/consent', () => {
      state.consent = { granted_at: null };
      return new HttpResponse(null, { status: 204 });
    }),
  ];

  return { handlers, state };
}
