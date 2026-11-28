import type { DueFlashcard } from '@/api/generated/model';
import { HoverableCardActionArea } from '@/components/cards/HoverableCardActionArea.tsx';
import { MetadataRow } from '@/components/cards/MetadataRow.tsx';
import { ReviewIcon } from '@/theme/Icons.tsx';
import { tabularNums } from '@/theme/theme.ts';
import { Box, Button, Typography } from '@mui/material';
import { useTranslation } from 'react-i18next';
import { DashboardSection } from './DashboardSection.tsx';

interface DueForReviewProps {
  total: number;
  next: DueFlashcard;
  onStart: () => void;
}

/** How many flashcards are due, and the first of them, each a way into the review. */
export const DueForReview = ({ total, next, onStart }: DueForReviewProps) => {
  const { t } = useTranslation();

  return (
    <DashboardSection title={t('landing.dueForReview.title')}>
      <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 2.5 }}>
        <Box>
          <Typography
            component="p"
            sx={{ fontSize: '3.5rem', lineHeight: 1, fontWeight: 600, ...tabularNums }}
          >
            {total}
          </Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.5 }}>
            {t('landing.dueForReview.count', { count: total })}
          </Typography>
        </Box>

        <HoverableCardActionArea
          onClick={onStart}
          sx={{ borderLeft: 3, borderColor: 'primary.main', pl: 2, pr: 1, py: 0.5 }}
        >
          <MetadataRow
            items={[t('landing.dueForReview.nextUp'), next.book_title, next.chapter_name]}
          />
          <Typography variant="body1" sx={{ fontStyle: 'italic', overflowWrap: 'anywhere' }}>
            {next.question}
          </Typography>
        </HoverableCardActionArea>

        <Button variant="contained" startIcon={<ReviewIcon />} onClick={onStart}>
          {t('landing.dueForReview.start')}
        </Button>
      </Box>
    </DashboardSection>
  );
};
