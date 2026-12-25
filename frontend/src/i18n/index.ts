import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import { en } from './locales/en';
import { zhTW } from './locales/zh-TW';

/**
 * Pick the initial language from the browser: Traditional Chinese
 * (`zh-TW`, `zh-Hant`, `zh-HK`, `zh-MO`) gets the zh-TW copy, everything
 * else falls back to English. There is no language switcher yet.
 */
function initialLanguage(): string {
  const preferred =
    typeof navigator === 'undefined' ? [] : navigator.languages ?? [navigator.language];
  return preferred.some((language) => /^zh-(tw|hant|hk|mo)\b/i.test(language))
    ? 'zh-TW'
    : 'en';
}

export const defaultNS = 'translation';

/**
 * Every piece of user-facing copy lives in `./locales/<language>/`. Components
 * read it with `useTranslation()`; plain modules (helpers, hooks building
 * messages outside render) use the `i18n.t` exported here.
 *
 * Initialised synchronously with bundled resources, so the first render
 * already has its copy and there is no loading state to handle.
 */
void i18n.use(initReactI18next).init({
  lng: initialLanguage(),
  fallbackLng: 'en',
  defaultNS,
  resources: { en: { [defaultNS]: en }, 'zh-TW': { [defaultNS]: zhTW } },
  interpolation: {
    // React escapes rendered strings itself.
    escapeValue: false,
  },
});

export { i18n };
