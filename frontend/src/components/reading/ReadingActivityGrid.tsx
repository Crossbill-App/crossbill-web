import { browserLocale, formatDate } from '@/utils/date.ts';
import { Box, useTheme } from '@mui/material';
import type { TFunction } from 'i18next';
import { DateTime, Info } from 'luxon';
import {
  cloneElement,
  useEffect,
  useMemo,
  useRef,
  type ReactElement,
  type SVGAttributes,
} from 'react';
import { ActivityCalendar, type Activity, type DayIndex } from 'react-activity-calendar';
import { useTranslation } from 'react-i18next';
// Shipped separately; the library imports none of it itself.
import 'react-activity-calendar/tooltips.css';

/** What the grid needs of an activity response, and no more. */
interface ActivityGridData {
  window_start: string;
  window_end: string;
  days: { date: string; pages: number; level: number }[];
}

interface ReadingActivityGridProps {
  /**
   * The reading to draw, or `null` for the blank year a reader with nothing
   * read yet is shown -- an empty grid says what no grid at all cannot.
   */
  activity: ActivityGridData | null;
  /** What else there is to say about a day, appended to its label. */
  dayNote?: (isoDate: string) => string | undefined;
  blockSize?: number;
  /** PROTOTYPE: lets the landing page animate chosen squares. */
  decorateBlock?: (
    block: ReactElement<SVGAttributes<SVGRectElement>>,
    day: Activity
  ) => ReactElement;
}

/** The window a grid spans, and the days in it with a session. */
type ActivityWindow = Pick<ActivityGridData, 'window_start' | 'window_end' | 'days'>;

const DEFAULT_BLOCK_SIZE = 12;

/** Days a grid spans, the last one included -- the window the backend draws. */
const ACTIVITY_WINDOW_DAYS = 365;

/** The gap between two squares, as a share of the square itself. */
const MARGIN_RATIO = 1 / 3;

const SCROLL_CONTAINER = 'react-activity-calendar__scroll-container';

/** The footer slot the calendar keeps for a total. */
const FOOTER_CAPTION = 'react-activity-calendar__count';

/**
 * The backend sends only the days with a session, so the window's own bounds go
 * in as empty days; the library fills every gap between its first and last.
 */
const withWindowBounds = (activity: ActivityWindow): Activity[] => {
  const byDate = new Map<string, Activity>(
    activity.days.map((day) => [day.date, { date: day.date, count: day.pages, level: day.level }])
  );

  for (const date of [activity.window_start, activity.window_end]) {
    if (!byDate.has(date)) {
      byDate.set(date, { date, count: 0, level: 0 });
    }
  }

  return [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
};

/** The year ending today, with no day coloured on it. */
const emptyWindow = (): ActivityWindow => ({
  window_start: DateTime.now()
    .minus({ days: ACTIVITY_WINDOW_DAYS - 1 })
    .toFormat('yyyy-MM-dd'),
  window_end: DateTime.now().toFormat('yyyy-MM-dd'),
  days: [],
});

/**
 * `getStartOfWeek` counts 1-7 from Monday against the calendar's 0-6 from
 * Sunday, hence the modulo. Firefox exposes no week info and always says Monday.
 */
const useCalendarLocale = () =>
  useMemo(() => {
    const locale = browserLocale();

    return {
      locale,
      months: Info.months('short', { locale }),
      weekStart: (Info.getStartOfWeek({ locale }) % 7) as DayIndex,
    };
  }, []);

/**
 * Labels the square and fills its tooltip both, since a phone has no pointer to
 * hover with and the label is its only way to the number.
 */
const dayLabel = (t: TFunction, day: Activity, note?: string) => {
  const date = formatDate(day.date);
  if (day.level === 0) {
    return t('components.readingActivityGrid.dayLabel.empty', { date });
  }

  const reading = t('components.readingActivityGrid.dayLabel.pages', { count: day.count, date });
  return note ? t('components.readingActivityGrid.dayLabel.withNote', { reading, note }) : reading;
};

/**
 * A year of squares, one per day, darker the more of the book that day got
 * through, scrolling sideways in a column too narrow for it.
 *
 * The scrolling is the calendar's own, so this box sizes and pads rather than
 * scrolls. The weekday rail stays off: those labels are drawn at negative x
 * inside the SVG, so they scroll away with it rather than staying pinned.
 */
export const ReadingActivityGrid = ({
  activity,
  dayNote,
  blockSize = DEFAULT_BLOCK_SIZE,
  decorateBlock,
}: ReadingActivityGridProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const { locale, months, weekStart } = useCalendarLocale();
  // A reader with nothing read still gets a year of squares, all uncoloured.
  const activityWindow = useMemo(() => activity ?? emptyWindow(), [activity]);
  const data = useMemo(() => withWindowBounds(activityWindow), [activityWindow]);
  const section = useRef<HTMLDivElement>(null);

  // Opened on the most recent weeks. Reached by class because the component
  // forwards a ref to its outer element only, and a frame late because the
  // grid is still being laid out on the first pass.
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      const scroller = section.current?.querySelector(`.${SCROLL_CONTAINER}`);
      if (scroller) {
        scroller.scrollLeft = scroller.scrollWidth;
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [data, blockSize]);

  const asMonth = (date: string) =>
    DateTime.fromISO(date).setLocale(locale).toLocaleString({ month: 'short', year: 'numeric' });

  const windowLabel = t('components.readingActivityGrid.window', {
    start: asMonth(activityWindow.window_start),
    end: asMonth(activityWindow.window_end),
  });

  return (
    <Box
      ref={section}
      sx={{
        // So the calendar's `max-width: 100%` has a real width to measure
        // against; a grid child sized `auto` refuses to shrink.
        minWidth: 0,
        // The squares' 1px stroke paints half a pixel past the SVG's width,
        // which the scroll container would otherwise clip.
        [`& .${SCROLL_CONTAINER}`]: { paddingRight: '2px', paddingBottom: 1 },
        [`& .${FOOTER_CAPTION}`]: { color: 'text.secondary' },
      }}
    >
      <ActivityCalendar
        data={data}
        // The app has one colour scheme; the calendar would otherwise follow
        // the reader's OS setting into its own grey dark ramp.
        colorScheme="light"
        theme={{
          light: [theme.customColors.activityGrid.empty, theme.customColors.activityGrid.full],
        }}
        blockSize={blockSize}
        blockMargin={Math.round(blockSize * MARGIN_RATIO)}
        // A scale from less to more explains nothing on a grid with neither.
        showColorLegend={activity !== null}
        labels={{
          months,
          legend: {
            less: t('components.readingActivityGrid.legend.less'),
            more: t('components.readingActivityGrid.legend.more'),
          },
          totalCount: activity
            ? t('components.readingActivityGrid.totalCount.pages', { window: windowLabel })
            : t('components.readingActivityGrid.totalCount.empty', { window: windowLabel }),
        }}
        renderBlock={(block, day) => {
          const labelled = cloneElement(block, {
            role: 'img',
            'aria-label': dayLabel(t, day, dayNote?.(day.date)),
          });
          return decorateBlock ? decorateBlock(labelled, day) : labelled;
        }}
        tooltips={{ activity: { text: (day) => dayLabel(t, day, dayNote?.(day.date)) } }}
        weekStart={weekStart}
      />
    </Box>
  );
};
