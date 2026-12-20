import {
  getGetAnalyticsConsentQueryOptions,
  recordAnalyticsEvent as postAnalyticsEvent,
} from '@/api/generated/analytics/analytics.ts';
import type { AnalyticsEventRequest, FormFactor } from '@/api/generated/model';
import { useSettings } from '@/context/SettingsContext';
import { theme } from '@/theme/theme';
import { isCancelledError, QueryClient, useQueryClient } from '@tanstack/react-query';
import { rootRouteId, useRouter } from '@tanstack/react-router';
import { useEffect, useLayoutEffect, useRef } from 'react';

type AnalyticsEvent = AnalyticsEventRequest['event'];

// Where the signed-in User's Analytics Consent is read from, while the
// instance has analytics on; null otherwise.
let consentQueryClient: QueryClient | null = null;

const formFactor = (width: number): FormFactor => {
  const { sm, lg } = theme.breakpoints.values;
  if (width < sm) return 'phone';
  return width < lg ? 'tablet' : 'desktop';
};

// A page that stops observing the consent cancels the fetch this may be
// waiting on; it is asked for again while recording still reads it here.
const consentOf = async (queryClient: QueryClient) => {
  for (;;) {
    try {
      return await queryClient.ensureQueryData(getGetAnalyticsConsentQueryOptions());
    } catch (error) {
      if (!isCancelledError(error) || consentQueryClient !== queryClient) throw error;
    }
  }
};

const sendIfConsented = async (queryClient: QueryClient, request: AnalyticsEventRequest) => {
  const consent = await consentOf(queryClient);
  if (consent.granted_at !== null) {
    await postAnalyticsEvent(request);
  }
};

/** Records an Analytics Event, if the User has granted Analytics Consent, without waiting. */
export function recordAnalyticsEvent(event: AnalyticsEvent): void {
  const queryClient = consentQueryClient;
  if (queryClient === null) return;
  const request = {
    event,
    form_factor: formFactor(window.innerWidth),
    viewport: { width: window.innerWidth, height: window.innerHeight },
  };
  sendIfConsented(queryClient, request).catch(() => undefined);
}

/**
 * Records `event` each time it comes on screen: on mount, and whenever it
 * changes from null or from another event. Re-renders record nothing.
 */
export function useRecordAnalyticsEventOnShow(event: AnalyticsEvent | null): void {
  const recorded = useRef<string | null>(null);

  useEffect(() => {
    const shown = event === null ? null : JSON.stringify(event);
    if (shown === recorded.current) return;
    recorded.current = shown;
    if (event !== null) recordAnalyticsEvent(event);
  }, [event]);
}

const bookIdOf = (params: object): number | null =>
  'bookId' in params ? Number(params.bookId) : null;

/**
 * Lets `recordAnalyticsEvent` send while mounted, and records a page viewed
 * event on mount and on every later change of path. Mount it once signed in.
 */
export function useAnalyticsRecording(): void {
  const { featureFlags } = useSettings();
  const queryClient = useQueryClient();
  const router = useRouter();
  const enabled = featureFlags?.analytics === true;
  const recordedPathname = useRef<string | null>(null);

  // A layout effect, so the pages' own effects can already record.
  useLayoutEffect(() => {
    if (!enabled) return;
    consentQueryClient = queryClient;
    return () => {
      consentQueryClient = null;
    };
  }, [enabled, queryClient]);

  useEffect(() => {
    if (!enabled) return;
    const recordPageViewed = () => {
      const { location, resolvedLocation, matches } = router.state;
      // Mid-navigation, as on signing in, the matches are still the page being left.
      if (resolvedLocation?.pathname !== location.pathname) return;
      if (location.pathname === recordedPathname.current) return;
      recordedPathname.current = location.pathname;
      const page = matches[matches.length - 1];
      if (page.routeId === rootRouteId) return;
      recordAnalyticsEvent({
        name: 'page_viewed',
        route: page.fullPath,
        book_id: bookIdOf(page.params),
      });
    };
    recordPageViewed();
    return router.subscribe('onResolved', recordPageViewed);
  }, [enabled, router]);
}
