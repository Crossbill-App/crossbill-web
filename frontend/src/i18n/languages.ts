/** The languages the app has copy in, each named in itself. */
export const LANGUAGE_NAMES = {
  en: 'English',
  'zh-TW': '繁體中文',
} as const;

export type Language = keyof typeof LANGUAGE_NAMES;
export const LANGUAGES = Object.keys(LANGUAGE_NAMES) as Language[];

export const DEFAULT_LANGUAGE: Language = 'en';

/** Where the language chosen in the settings is remembered, per browser. */
const LANGUAGE_KEY = 'crossbill.language';

/** The app's language for a browser language tag, if there is one. */
const supportedLanguage = (tag: string): Language | undefined => {
  if (/^en\b/i.test(tag)) return 'en';
  // The regions and the script that write Traditional Chinese.
  if (/^zh-(tw|hant|hk|mo)\b/i.test(tag)) return 'zh-TW';
  return undefined;
};

/** The first of the browser's languages, in its order of preference, that the app has. */
export const preferredLanguage = (tags: readonly string[]): Language =>
  tags.map(supportedLanguage).find((language) => language !== undefined) ?? DEFAULT_LANGUAGE;

const storedLanguage = (): Language | undefined => {
  try {
    const stored = window.localStorage.getItem(LANGUAGE_KEY);
    return LANGUAGES.find((language) => language === stored);
  } catch {
    // Storage the browser refuses to hand over.
    return undefined;
  }
};

/** The language chosen in the settings, else the one the browser asks for. */
export const initialLanguage = (): Language => {
  // Unit tests run in node, whose `navigator` reports the machine's language.
  if (typeof window === 'undefined') return DEFAULT_LANGUAGE;
  return storedLanguage() ?? preferredLanguage(navigator.languages);
};

export const saveLanguage = (language: Language): void => {
  try {
    window.localStorage.setItem(LANGUAGE_KEY, language);
  } catch {
    // Storage turned off, or full.
  }
};
