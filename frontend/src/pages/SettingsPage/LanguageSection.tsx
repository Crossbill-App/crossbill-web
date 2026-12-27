import { SectionTitle } from '@/components/typography/SectionTitle.tsx';
import { LANGUAGE_NAMES, LANGUAGES, saveLanguage, type Language } from '@/i18n/languages.ts';
import { Box, MenuItem, TextField } from '@mui/material';
import { useId } from 'react';
import { useTranslation } from 'react-i18next';

export const LanguageSection = () => {
  const { t, i18n } = useTranslation();
  const titleId = useId();

  const changeLanguage = (language: Language) => {
    saveLanguage(language);
    void i18n.changeLanguage(language);
  };

  return (
    <Box component="section" aria-labelledby={titleId} sx={{ mt: 6 }}>
      <SectionTitle id={titleId} showDivider>
        {t('settings.language.title')}
      </SectionTitle>
      <TextField
        select
        fullWidth
        value={i18n.language}
        onChange={(event) => changeLanguage(event.target.value as Language)}
        slotProps={{ select: { labelId: titleId } }}
      >
        {LANGUAGES.map((language) => (
          <MenuItem key={language} value={language} lang={language}>
            {LANGUAGE_NAMES[language]}
          </MenuItem>
        ))}
      </TextField>
    </Box>
  );
};
