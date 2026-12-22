import { ShowMoreButton } from '@/components/buttons/ShowMoreButton.tsx';
import { useOverflows } from '@/hooks/useOverflows.ts';
import { clampToLines } from '@/utils/clampToLines.ts';
import { Box, Typography } from '@mui/material';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { AnsweredDigestQuestion } from '../aiChatSessionVariants.ts';
import { UserBubble } from './AIChatMessageList.tsx';

const COLLAPSED_ANSWER_LINES = 3;

/** The user's answer to a digest question, quoting the question, as their opening message. */
export const AnsweredQuestionBubble = ({ question, userAnswer }: AnsweredDigestQuestion) => {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const answer = useRef<HTMLParagraphElement>(null);
  const overflows = useOverflows(answer, userAnswer, expanded);

  return (
    <UserBubble>
      <Box
        component="section"
        aria-label={t('structure.chapterDetail.aiChatSession.answeredQuestion.question')}
      >
        <Typography
          component="blockquote"
          variant="body2"
          sx={{
            m: 0,
            mb: 1,
            pl: 1.5,
            borderLeft: 3,
            borderColor: 'currentColor',
            fontStyle: 'italic',
            opacity: 0.85,
          }}
        >
          {question}
        </Typography>
        <Typography
          ref={answer}
          variant="body1"
          sx={{
            whiteSpace: 'pre-wrap',
            ...(expanded ? {} : clampToLines(COLLAPSED_ANSWER_LINES)),
          }}
        >
          {userAnswer}
        </Typography>
        {(overflows || expanded) && (
          <ShowMoreButton
            color="inherit"
            expanded={expanded}
            onToggle={() => setExpanded(!expanded)}
          />
        )}
      </Box>
    </UserBubble>
  );
};
