import { expect, test } from 'vitest';
import { preferredLanguage } from './languages';

test.each([
  { tags: ['zh-TW', 'en-US'], language: 'zh-TW' },
  { tags: ['zh-Hant-HK'], language: 'zh-TW' },
  { tags: ['en-US', 'zh-TW'], language: 'en' },
  { tags: ['fi-FI', 'zh-HK', 'en'], language: 'zh-TW' },
  { tags: ['zh-CN'], language: 'en' },
  { tags: [], language: 'en' },
])('a browser asking for $tags gets $language', ({ tags, language }) => {
  expect(preferredLanguage(tags)).toBe(language);
});
