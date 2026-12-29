import type { LibraryActivity, LibraryStatistics } from '@/api/generated/model';
import { FadeInOut } from '@/components/animations/FadeInOut.tsx';
import { EmptyStateText } from '@/components/EmptyStateText.tsx';
import { ReadingActivityGrid } from '@/components/reading/ReadingActivityGrid.tsx';
import { Stat, type StatProps } from '@/components/reading/Stat.tsx';
import { formatDay, formatSeconds } from '@/utils/date.ts';
import { Alert, Box, useMediaQuery } from '@mui/material';
import type { TFunction } from 'i18next';
import { motion } from 'motion/react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { DashboardSection } from './DashboardSection.tsx';
import { useReadingActivity } from './landingQueries.ts';
import { RECENT_ROW_WIDTH } from './RecentBooks.tsx';
import { useUnseenReadingDays } from './useUnseenReadingDays.ts';

/** Books a day is named by before the rest are counted instead. */
const NAMED_PER_DAY = 3;

/**
 * The narrowest the numbers may be squeezed to. Any wider and the floor, the
 * gap and a year of default squares outgrow the content column at `lg`.
 */
const STATISTICS_COLUMN = 260;

const STATISTICS_GAP = 32;

const ROOMY_BLOCK_SIZE = 15;

/** A media query counts the scrollbar in, leaving some 15px less to lay out in. */
const ROOMY_SLACK = 40;

/**
 * The narrowest viewport that fits a whole year of `ROOMY_BLOCK_SIZE` squares
 * beside the numbers: 53 columns of a square plus its third of a gap, then the
 * statistics column, the gap and the page's own 48px of gutter.
 */
const ROOMY_VIEWPORT =
  53 * (ROOMY_BLOCK_SIZE + 5) + STATISTICS_COLUMN + STATISTICS_GAP + 48 + ROOMY_SLACK;

/** From `lg` up: the numbers beside the grid, or in one row under it to leave room beside. */
const WIDE_LAYOUT = {
  full: {
    areas: '"statistics grid"',
    // The grid takes the width a year needs and the numbers take what is left:
    // it is the grid's right edge that has to meet the covers.
    columns: `minmax(${STATISTICS_COLUMN}px, 1fr) auto`,
    statisticsColumns: 'repeat(2, 1fr)',
    statisticsJustify: 'normal',
  },
  compact: {
    areas: '"grid" "statistics"',
    columns: 'minmax(0, 1fr)',
    statisticsColumns: 'repeat(6, auto)',
    statisticsJustify: 'space-between',
  },
};

/** The books of one day, as the reader would say them. */
const booksLabel = (t: TFunction, titles: string[]) => {
  if (titles.length <= NAMED_PER_DAY) {
    return titles.join(', ');
  }
  const rest = titles.length - NAMED_PER_DAY;
  return t('landing.readingActivity.booksAndMore', {
    titles: titles.slice(0, NAMED_PER_DAY).join(', '),
    count: rest,
  });
};

/**
 * What was read on each day. The response names each book once and references
 * it by id, so the titles are joined back up here.
 */
const booksByDay = (
  t: TFunction,
  activity: LibraryActivity | null | undefined
): Map<string, string> => {
  const titles = new Map((activity?.books ?? []).map((book) => [book.id, book.title]));

  return new Map(
    (activity?.days ?? []).map((day) => [
      day.date,
      booksLabel(
        t,
        day.book_ids.map((id) => titles.get(id)).filter((title) => title !== undefined)
      ),
    ])
  );
};

/** The year said in numbers, in the order a reader would ask for them. */
const statisticsSummary = (t: TFunction, statistics: LibraryStatistics): StatProps[] => [
  {
    value: formatSeconds(statistics.reading_seconds_today),
    label: t('landing.readingActivity.statistics.timeReadToday'),
  },
  { value: formatDay(statistics.last_read), label: t('common.labels.lastRead') },
  {
    value: t('common.counts.days', { count: statistics.streak_days }),
    label: t('landing.readingActivity.statistics.currentStreak'),
  },
  { value: String(statistics.days_read), label: t('landing.readingActivity.statistics.daysRead') },
  {
    value: String(statistics.books_read),
    label: t('landing.readingActivity.statistics.booksRead'),
  },
  {
    value: formatSeconds(statistics.total_reading_seconds),
    label: t('landing.readingActivity.statistics.totalTimeRead'),
  },
];

interface ReadingActivityProps {
  compact?: boolean;
  /** Whether the page has finished its entrance. */
  entered: boolean;
}

/**
 * The dashboard's year of reading. A reader with nothing on the grid still gets
 * the grid, empty, with a line saying what will colour it: a blank year reads
 * as a year yet to be filled, where a missing section reads as a missing page.
 * The numbers wait until there is something to count.
 */
export const ReadingActivity = ({ compact = false, entered }: ReadingActivityProps) => {
  const { t } = useTranslation();
  const { data, isError, isSuccess } = useReadingActivity();
  const activity = data?.activity;
  const statistics = data?.statistics;
  const read = useMemo(() => booksByDay(t, activity), [t, activity]);
  const [gridShown, setGridShown] = useState(false);
  const showGrid = () => setGridShown(true);
  const unseenDays = useUnseenReadingDays(activity, gridShown);
  const roomy = useMediaQuery(`(min-width: ${ROOMY_VIEWPORT}px)`) && !compact;
  const blockSize = roomy ? ROOMY_BLOCK_SIZE : undefined;
  const beside = useMediaQuery((theme) => theme.breakpoints.up('lg')) && !compact;
  const wide = compact ? WIDE_LAYOUT.compact : WIDE_LAYOUT.full;

  const empty = isSuccess && !activity;

  return (
    <DashboardSection title={t('landing.readingActivity.title')}>
      {isError && (
        <Box sx={{ py: 3 }}>
          <Alert severity="error">{t('landing.readingActivity.loadError')}</Alert>
        </Box>
      )}

      {empty && (
        <>
          <EmptyStateText>{t('landing.readingActivity.empty')}</EmptyStateText>

          <Box sx={{ mt: 3, maxWidth: { lg: `${RECENT_ROW_WIDTH}px` } }}>
            <ReadingActivityGrid
              activity={null}
              blockSize={blockSize}
              pageEntered={entered}
              onShown={showGrid}
            />
          </Box>
        </>
      )}

      {activity && (
        <Box
          sx={{
            display: 'grid',
            // The numbers read first on a phone, where the grid has to be
            // scrolled to be read at all.
            gridTemplateAreas: { xs: '"statistics" "grid"', lg: wide.areas },
            gridTemplateColumns: { xs: '1fr', lg: wide.columns },
            maxWidth: { lg: `${RECENT_ROW_WIDTH}px` },
            columnGap: `${STATISTICS_GAP}px`,
            rowGap: 3,
          }}
        >
          <Box
            component={motion.div}
            layout
            layoutDependency={compact}
            sx={{ gridArea: 'grid', minWidth: 0 }}
          >
            <ReadingActivityGrid
              activity={activity}
              dayNote={(date) => read.get(date)}
              bloomingDates={unseenDays}
              pageEntered={entered}
              onShown={showGrid}
              blockSize={blockSize}
            />
          </Box>

          {statistics && (
            // So the two columns read as one band.
            <Box sx={{ gridArea: 'statistics', alignSelf: 'center' }}>
              <FadeInOut ekey={beside ? 'beside' : 'under'} animateOnMount={false}>
                <Box
                  sx={{
                    display: 'grid',
                    gridTemplateColumns: {
                      xs: 'repeat(2, 1fr)',
                      sm: 'repeat(3, 1fr)',
                      lg: wide.statisticsColumns,
                    },
                    justifyContent: wide.statisticsJustify,
                    gap: 2,
                  }}
                >
                  {statisticsSummary(t, statistics).map((stat) => (
                    <Stat key={stat.label} value={stat.value} label={stat.label} />
                  ))}
                </Box>
              </FadeInOut>
            </Box>
          )}
        </Box>
      )}
    </DashboardSection>
  );
};
