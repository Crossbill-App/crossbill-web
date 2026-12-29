import { browserLocale, formatDate } from '@/utils/date.ts';
import { Box, keyframes, useTheme } from '@mui/material';
import type { TFunction } from 'i18next';
import { DateTime, Info } from 'luxon';
import { useInView } from 'motion/react';
import {
  cloneElement,
  useEffect,
  useEffectEvent,
  useId,
  useMemo,
  useRef,
  type CSSProperties,
  type RefObject,
} from 'react';
import {
  ActivityCalendar,
  type Activity,
  type BlockElement,
  type DayIndex,
} from 'react-activity-calendar';
import { useTranslation } from 'react-i18next';
// Shipped separately; the library imports none of it itself.
import 'react-activity-calendar/tooltips.css';
import { ActivityDayListbox } from './ActivityDayListbox.tsx';
import { planBloom } from './bloomPlan.ts';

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
  /** Days that bloom into their colour once the reader can see the grid. */
  bloomingDates?: readonly string[];
  /** False while the page's own entrance would drown the bloom. */
  pageEntered?: boolean;
  /** Called once most of the grid is on screen and the page has entered. */
  onShown?: () => void;
  blockSize?: number;
}

/** The window a grid spans, and the days in it with a session. */
type ActivityWindow = Pick<ActivityGridData, 'window_start' | 'window_end' | 'days'>;

const DEFAULT_BLOCK_SIZE = 12;

/** Days a grid spans, the last one included -- the window the backend draws. */
const ACTIVITY_WINDOW_DAYS = 365;

/** The gap between two squares, as a share of the square itself. */
const MARGIN_RATIO = 1 / 3;

/** The footer slot the calendar keeps for a total. */
const FOOTER_CAPTION = 'react-activity-calendar__count';

const BLOOMING_CLASS = 'blooming';

/** Milliseconds the eye gets to settle on the grid before the first day blooms. */
const BLOOM_LEAD_IN = 300;

/** The share of the grid that has to be on screen for it to count as seen. */
const SHOWN_SHARE = 0.6;

const bloomKeyframes = keyframes`
  0%   { transform: scale(1);    fill: var(--bloom-from); filter: drop-shadow(0 0 0 transparent); }
  25%  { transform: scale(0.45); fill: var(--bloom-from); filter: drop-shadow(0 0 0 transparent); }
  60%  { transform: scale(1.4);  fill: var(--bloom-to);  filter: drop-shadow(0 0 5px var(--bloom-to)); }
  100% { transform: scale(1);    fill: var(--bloom-to);  filter: drop-shadow(0 0 0 transparent); }
`;

/** Every day of the window. The backend sends only the days with a session. */
const everyDay = ({ window_start, window_end, days }: ActivityWindow): Activity[] => {
  const byDate = new Map(days.map((day) => [day.date, day]));
  const start = DateTime.fromISO(window_start, { zone: 'utc' });
  const { days: span } = DateTime.fromISO(window_end, { zone: 'utc' }).diff(start, 'days');

  return Array.from({ length: span + 1 }, (_, index) => {
    const date = start.plus({ days: index }).toFormat('yyyy-MM-dd');
    const day = byDate.get(date);
    return { date, count: day?.pages ?? 0, level: day?.level ?? 0 };
  });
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

const bloomingProps = (block: BlockElement, delay: number) => ({
  className: BLOOMING_CLASS,
  style: {
    ...block.props.style,
    '--bloom-to': block.props.fill,
    animationDelay: `${BLOOM_LEAD_IN + delay}ms`,
  } as CSSProperties,
});

const isBlooming = (node: Node): node is Element =>
  node instanceof Element && node.matches(`rect.${BLOOMING_CLASS}`);

/**
 * Keeps every bloom on one clock. On the first grid of a page load the calendar
 * replaces each square once its lazy tooltip loads, which would restart its bloom.
 */
const usePinnedBlooms = (section: RefObject<HTMLElement | null>, blooming: boolean) =>
  useEffect(() => {
    const root = section.current;
    if (!root || !blooming) return;

    const start = document.timeline.currentTime;
    const pin = (squares: Iterable<Node>) =>
      [...squares]
        .filter(isBlooming)
        .forEach((square) =>
          square.getAnimations().forEach((animation) => (animation.startTime = start))
        );
    pin(root.querySelectorAll('rect'));
    const observer = new MutationObserver((records) =>
      records.forEach((record) => pin(record.addedNodes))
    );
    observer.observe(root, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, [section, blooming]);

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
  bloomingDates,
  pageEntered = true,
  onShown,
  blockSize = DEFAULT_BLOCK_SIZE,
}: ReadingActivityGridProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const { locale, months, weekStart } = useCalendarLocale();
  // A reader with nothing read still gets a year of squares, all uncoloured.
  const activityWindow = useMemo(() => activity ?? emptyWindow(), [activity]);
  const data = useMemo(() => everyDay(activityWindow), [activityWindow]);
  const section = useRef<HTMLDivElement>(null);
  const bloom = useMemo(() => planBloom(bloomingDates ?? []), [bloomingDates]);
  const onScreen = useInView(section, { once: true, amount: SHOWN_SHARE });
  const shown = onScreen && pageEntered;
  usePinnedBlooms(section, shown && bloom.delays.size > 0);

  const optionId = useId();
  const labelOf = (day: Activity) => dayLabel(t, day, dayNote?.(day.date));

  const reportShown = useEffectEvent(() => onShown?.());
  useEffect(() => {
    if (shown) reportShown();
  }, [shown]);

  const asMonth = (date: string) =>
    DateTime.fromISO(date).setLocale(locale).toLocaleString({ month: 'short', year: 'numeric' });

  const windowLabel = t('components.readingActivityGrid.window', {
    start: asMonth(activityWindow.window_start),
    end: asMonth(activityWindow.window_end),
  });

  const summary = t('components.readingActivityGrid.summary', {
    window: windowLabel,
    count: activityWindow.days.filter((day) => day.level > 0).length,
  });

  return (
    <Box
      ref={section}
      sx={{
        // So the calendar's `max-width: 100%` has a real width to measure
        // against; a grid child sized `auto` refuses to shrink.
        minWidth: 0,
        [`& .${FOOTER_CAPTION}`]: { color: 'text.secondary' },
        '--bloom-from': theme.customColors.activityGrid.empty,
        '@media (prefers-reduced-motion: no-preference)': {
          [`& rect.${BLOOMING_CLASS}`]: {
            transformBox: 'fill-box',
            transformOrigin: 'center',
            animation: `${bloomKeyframes} ${bloom.duration}ms ease-out both`,
            // Held on its first frame, the empty square, until it can be seen.
            animationPlayState: shown ? 'running' : 'paused',
          },
        },
      }}
    >
      <ActivityDayListbox days={data} summary={summary} labelOf={labelOf} blockSize={blockSize}>
        <ActivityCalendar
          data={data}
          // The app has one colour scheme; the calendar would otherwise follow
          // the reader's OS setting into its own grey dark ramp.
          colorScheme="light"
          theme={{
            light: [
              theme.customColors.activityGrid.empty,
              ...theme.customColors.activityGrid.levels,
            ],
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
            const delay = bloom.delays.get(day.date);
            return cloneElement(block, {
              id: `${optionId}-${day.date}`,
              role: 'option',
              'aria-label': labelOf(day),
              ...(delay !== undefined && bloomingProps(block, delay)),
            });
          }}
          tooltips={{ activity: { text: labelOf } }}
          weekStart={weekStart}
        />
      </ActivityDayListbox>
    </Box>
  );
};
