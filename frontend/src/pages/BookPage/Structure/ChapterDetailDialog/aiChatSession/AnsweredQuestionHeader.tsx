import { ShowMoreButton } from '@/components/buttons/ShowMoreButton.tsx';
import { Eyebrow } from '@/components/typography/Eyebrow.tsx';
import { useOverflows } from '@/hooks/useOverflows.ts';
import { clampToLines } from '@/utils/clampToLines.ts';
import { Box, Typography } from '@mui/material';
import { useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { AnsweredDigestQuestion } from '../aiChatSessionVariants.ts';

const COLLAPSED_ANSWER_LINES = 3;

export const AnsweredQuestionHeader = ({ question, userAnswer }: AnsweredDigestQuestion) => {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const answer = useRef<HTMLParagraphElement>(null);
  const overflows = useOverflows(answer, userAnswer, expanded);
  const labelId = useId();

  return (
    <Box
      component="section"
      aria-labelledby={labelId}
      sx={{
        position: 'sticky',
        top: 0,
        zIndex: 1,
        bgcolor: 'background.paper',
        borderBottom: 1,
        borderColor: 'divider',
        pb: 1.5,
      }}
    >
      <Eyebrow id={labelId}>
        {t('structure.chapterDetail.aiChatSession.answeredQuestion.question')}
      </Eyebrow>
      <Typography variant="body2" sx={{ fontWeight: 600 }}>
        {question}
      </Typography>
      <Eyebrow sx={{ mt: 1 }}>
        {t('structure.chapterDetail.aiChatSession.answeredQuestion.userAnswer')}
      </Eyebrow>
      <Typography
        ref={answer}
        variant="body2"
        sx={{ whiteSpace: 'pre-wrap', ...(expanded ? {} : clampToLines(COLLAPSED_ANSWER_LINES)) }}
      >
        {userAnswer}
      </Typography>
      {(overflows || expanded) && (
        <ShowMoreButton expanded={expanded} onToggle={() => setExpanded(!expanded)} />
      )}
    </Box>
  );
};
