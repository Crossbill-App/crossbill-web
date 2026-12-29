import type { FeatureFlags } from '@/api/generated/model';
import { http, HttpResponse } from 'msw';
import { appSettings, aTokenResponse, aUser } from '../fixtures/auth';

export const authHandlers = [
  http.post('/api/v1/auth/refresh', () => HttpResponse.json(aTokenResponse())),
  http.post('/api/v1/auth/logout', () => new HttpResponse(null, { status: 204 })),
  http.get('/api/v1/users/me', () => HttpResponse.json(aUser())),
  http.get('/api/v1/settings', () => HttpResponse.json(appSettings())),
];

/** Settings with the given feature flags forced on or off. */
const settingsWithFlags = (flags: Partial<FeatureFlags>) =>
  http.get('/api/v1/settings', () =>
    HttpResponse.json(appSettings({ feature_flags: { ...appSettings().feature_flags, ...flags } }))
  );

/** Settings with the embeddings feature flag forced on or off. */
export const settingsWithEmbeddings = (enabled: boolean) =>
  settingsWithFlags({ embeddings: enabled });

/** Settings with the AI feature flag forced on or off. */
export const settingsWithAi = (enabled: boolean) => settingsWithFlags({ ai: enabled });

/** Settings with the user registrations feature flag forced on or off. */
export const settingsWithUserRegistrations = (enabled: boolean) =>
  settingsWithFlags({ user_registrations: enabled });

/** Settings with the analytics feature flag forced on or off. */
export const settingsWithAnalytics = (enabled: boolean) =>
  settingsWithFlags({ analytics: enabled });
