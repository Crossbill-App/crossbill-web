import { DigestQuestionsAnsweredIcon } from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes';
import { Box, Tooltip } from '@mui/material';
import { useTranslation } from 'react-i18next';

/** Marks a chapter whose Chapter Digest questions are all answered. */
export const DigestQuestionsAnsweredMark = ({ chapterName }: { chapterName: string }) => {
  const { t } = useTranslation();

  return (
    <Tooltip title={t('structure.chapterAccordion.digestQuestionsAnswered.tooltip')}>
      <Box
        component="span"
        role="img"
        aria-label={t('structure.chapterAccordion.digestQuestionsAnswered.label', { chapterName })}
        sx={{ display: 'inline-flex', color: 'primary.main' }}
      >
        <DigestQuestionsAnsweredIcon sx={{ fontSize: ICON_SIZE.inline }} />
      </Box>
    </Tooltip>
  );
};
