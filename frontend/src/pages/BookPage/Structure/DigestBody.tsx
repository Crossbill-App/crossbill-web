import type { ChapterDigestResponse } from '@/api/generated/model';
import { markdownStyles } from '@/theme/theme';
import { Box, CircularProgress, Typography, styled } from '@mui/material';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';

interface DigestBodyProps {
  digest?: ChapterDigestResponse | null;
  isGenerating?: boolean;
}

const MarkdownList = styled('ul')(({ theme }) => ({
  ...markdownStyles(theme),
  margin: 0,
  paddingLeft: theme.spacing(3),
  '& li': {
    marginBottom: theme.spacing(1),
  },
}));

export const DigestBody = ({ digest, isGenerating }: DigestBodyProps) => {
  const { t } = useTranslation();

  if (isGenerating) {
    return (
      <Box sx={(theme) => ({ p: theme.spacing(2), textAlign: 'center' })}>
        <CircularProgress size={24} />
        <Typography
          variant="body2"
          sx={[
            {
              color: 'text.secondary',
            },
            (theme) => ({ mt: theme.spacing(1) }),
          ]}
        >
          {t('structure.digestBody.generating')}
        </Typography>
      </Box>
    );
  }

  if (!digest) {
    return null;
  }

  return (
    <Box>
      <Typography variant="body1" sx={(theme) => ({ mb: theme.spacing(2.5) })}>
        {digest.summary}
      </Typography>

      <Typography variant="body1" sx={(theme) => ({ mb: theme.spacing(1.5), fontWeight: 600 })}>
        {t('structure.digestBody.keyPoints')}
      </Typography>
      <MarkdownList>
        {digest.keypoints.map((point, idx) => (
          <li key={idx}>
            <ReactMarkdown>{point}</ReactMarkdown>
          </li>
        ))}
      </MarkdownList>
    </Box>
  );
};
