import type { ReadingSession, StandardPageRange } from '@/api/generated/model';
import { countLabel } from '@/utils/counts.ts';
import { formatDate, formatSeconds, formatTime } from '@/utils/date.ts';
import { Box, Typography } from '@mui/material';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';

interface SessionCardProps {
  session: ReadingSession;
}

const pagesLine = (t: TFunction, session: ReadingSession) => {
  const pagesRead = t('book.statistics.sessionCard.pagesRead', {
    pages: countLabel(session.pages_read, 'pages'),
  });
  if (session.read_ranges.length === 0) {
    return pagesRead;
  }
  const ranges = session.read_ranges.map((pages) => pageRange(t, pages)).join(', ');
  return t('book.statistics.sessionCard.pagesReadIn', { pagesRead, ranges });
};

const pageRange = (t: TFunction, { first, last }: StandardPageRange) =>
  first === last ? String(first) : t('book.statistics.sessionCard.pageRange', { first, last });

/**
 * One reading session in the sessions list: when it happened, which pages it
 * read and how long its pages were on screen.
 *
 * Padded like the other list cards so the rows line up. Nothing here is clickable yet, so the card is a plain `Box` rather than the
 * hoverable action area: a button that opens nothing would promise a detail
 * view the tab does not have.
 */
export const SessionCard = ({ session }: SessionCardProps) => {
  const { t } = useTranslation();

  return (
    <Box sx={{ px: 2.5, py: 1 }}>
      <Typography variant="h3" sx={{ mb: 0.5 }}>
        {t('book.statistics.sessionCard.title', {
          date: formatDate(session.start_time),
          time: formatTime(session.start_time),
        })}
      </Typography>

      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
        {pagesLine(t, session)}
      </Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
        {t('book.statistics.sessionCard.readingTime', {
          readingTime: formatSeconds(session.reading_seconds),
        })}
      </Typography>
    </Box>
  );
};
