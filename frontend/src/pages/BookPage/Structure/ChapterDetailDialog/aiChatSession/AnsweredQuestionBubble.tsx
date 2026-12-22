import { ExpandableText } from '@/components/ExpandableText.tsx';
import { Box, Typography } from '@mui/material';
import { useTranslation } from 'react-i18next';

import type { AnsweredDigestQuestion } from '../aiChatSessionVariants.ts';
import { UserBubble } from './AIChatMessageList.tsx';

const COLLAPSED_ANSWER_LINES = 3;

/** The user's answer to a digest question, quoting the question, as their opening message. */
export const AnsweredQuestionBubble = ({ question, userAnswer }: AnsweredDigestQuestion) => {
  const { t } = useTranslation();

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
        <ExpandableText text={userAnswer} lines={COLLAPSED_ANSWER_LINES} toggleColor="inherit">
          <Typography variant="body1" sx={{ whiteSpace: 'pre-wrap' }}>
            {userAnswer}
          </Typography>
        </ExpandableText>
      </Box>
    </UserBubble>
  );
};
