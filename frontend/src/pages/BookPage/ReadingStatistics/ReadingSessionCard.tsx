import type { ReadingSession, StandardPageRange } from '@/api/generated/model';
import { countLabel } from '@/utils/counts.ts';
import { formatDate, formatSeconds, formatTime } from '@/utils/date.ts';
import { Box, Typography } from '@mui/material';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';

interface ReadingSessionCardProps {
  readingSession: ReadingSession;
}

const pagesLine = (t: TFunction, readingSession: ReadingSession) => {
  const pagesRead = t('book.statistics.readingSessionCard.pagesRead', {
    pages: countLabel(readingSession.pages_read, 'pages'),
  });
  if (readingSession.standard_page_ranges.length === 0) {
    return pagesRead;
  }
  const ranges = readingSession.standard_page_ranges.map((pages) => pageRange(t, pages)).join(', ');
  return t('book.statistics.readingSessionCard.pagesReadIn', { pagesRead, ranges });
};

const pageRange = (t: TFunction, { first, last }: StandardPageRange) =>
  first === last
    ? String(first)
    : t('book.statistics.readingSessionCard.pageRange', { first, last });

/**
 * One Reading Session in the list: when it happened, which pages it
 * read and how long its pages were on screen.
 *
 * Padded like the other list cards so the rows line up. Nothing here is clickable yet, so the card is a plain `Box` rather than the
 * hoverable action area: a button that opens nothing would promise a detail
 * view the tab does not have.
 */
export const ReadingSessionCard = ({ readingSession }: ReadingSessionCardProps) => {
  const { t } = useTranslation();

  return (
    <Box sx={{ px: 2.5, py: 1 }}>
      <Typography variant="h3" sx={{ mb: 0.5 }}>
        {t('book.statistics.readingSessionCard.title', {
          date: formatDate(readingSession.start_time),
          time: formatTime(readingSession.start_time),
        })}
      </Typography>

      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
        {pagesLine(t, readingSession)}
      </Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
        {t('book.statistics.readingSessionCard.readingTime', {
          readingTime: formatSeconds(readingSession.reading_seconds),
        })}
      </Typography>
    </Box>
  );
};
