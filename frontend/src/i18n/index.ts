import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import { DEFAULT_LANGUAGE, initialLanguage, type Language } from './languages';
import { en } from './locales/en';
import { zhTW } from './locales/zh-TW';

export const defaultNS = 'translation';

// The page names its language, so that screen readers pronounce it and the
// browser picks its glyphs accordingly. Unit tests run without a document.
i18n.on('languageChanged', (language) => {
  if (typeof document !== 'undefined') document.documentElement.lang = language;
});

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
  fallbackLng: DEFAULT_LANGUAGE,
  defaultNS,
  resources: {
    en: { [defaultNS]: en },
    'zh-TW': { [defaultNS]: zhTW },
  } satisfies Record<Language, object>,
  interpolation: {
    // React escapes rendered strings itself.
    escapeValue: false,
  },
});

export { i18n };
