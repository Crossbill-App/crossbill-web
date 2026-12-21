import { DigestQuestionsAnsweredIcon, DigestQuestionsUnansweredIcon } from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes';
import { Box, Tooltip } from '@mui/material';
import { useTranslation } from 'react-i18next';
import type { QuestionCount } from './digestQuestions';

interface DigestQuestionsIndicatorProps {
  questionCount: QuestionCount;
  chapterName: string;
}

/**
 * Whether a chapter's Chapter Digest questions are all answered, or nothing
 * when the chapter has no questions to answer.
 */
export const DigestQuestionsIndicator = ({
  questionCount: { answered, total },
  chapterName,
}: DigestQuestionsIndicatorProps) => {
  const { t } = useTranslation();
  if (total === 0) return null;

  const allAnswered = answered === total;
  const status = allAnswered
    ? t('structure.chapterAccordion.digestQuestions.allAnswered')
    : t('structure.chapterAccordion.digestQuestions.someAnswered', { answered, count: total });
  const Icon = allAnswered ? DigestQuestionsAnsweredIcon : DigestQuestionsUnansweredIcon;

  return (
    <Tooltip title={status}>
      <Box
        component="span"
        role="img"
        aria-label={t('structure.chapterAccordion.digestQuestions.label', { chapterName, status })}
        sx={{ display: 'inline-flex', color: allAnswered ? 'primary.main' : 'inherit' }}
      >
        <Icon sx={{ fontSize: ICON_SIZE.inline }} />
      </Box>
    </Tooltip>
  );
};
