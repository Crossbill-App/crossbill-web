import type { PaginatedResponseDueFlashcard } from '@/api/generated/model';
import { HoverableCardActionArea } from '@/components/cards/HoverableCardActionArea.tsx';
import { MetadataRow } from '@/components/cards/MetadataRow.tsx';
import { tabularNums } from '@/theme/theme.ts';
import { clampToLines } from '@/utils/clampToLines.ts';
import { Box, Typography } from '@mui/material';
import { useTranslation } from 'react-i18next';
import { DashboardSection } from './DashboardSection.tsx';

interface DueForReviewProps {
  due: PaginatedResponseDueFlashcard;
  onStart: () => void;
}

/** How many flashcards are due, beside the first of them. The whole row starts the Review. */
export const DueForReview = ({ due, onStart }: DueForReviewProps) => {
  const { t } = useTranslation();
  const [next] = due.items;

  return (
    <DashboardSection title={t('landing.dueForReview.title')}>
      <HoverableCardActionArea
        onClick={onStart}
        sx={{ display: 'flex', alignItems: 'center', gap: 2, py: 1, px: 0.5 }}
      >
        <Typography
          component="span"
          sx={{ fontSize: '3.5rem', lineHeight: 1, fontWeight: 600, flexShrink: 0, ...tabularNums }}
        >
          {due.total}
        </Typography>
        <Box
          sx={{ flex: 1, minWidth: 0, borderLeft: 3, borderColor: 'primary.main', pl: 2, py: 0.5 }}
        >
          <MetadataRow items={[next.book_title, next.chapter_name]} />
          <Typography
            variant="body1"
            sx={{ fontStyle: 'italic', overflowWrap: 'anywhere', ...clampToLines(4) }}
          >
            {next.question}
          </Typography>
        </Box>
      </HoverableCardActionArea>
    </DashboardSection>
  );
};
