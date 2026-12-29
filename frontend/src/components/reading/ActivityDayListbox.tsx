import { Box, Popper } from '@mui/material';
import { useEffect, useEffectEvent, useRef, type ReactNode, type RefObject } from 'react';
import type { Activity } from 'react-activity-calendar';
import { useDayNavigation } from './useDayNavigation.ts';

const SCROLL_CONTAINER = 'react-activity-calendar__scroll-container';

const MONTH_LABELS = 'react-activity-calendar__legend-month';

const FOOTER = 'react-activity-calendar__footer';

/** The look of the calendar's own tooltip, which opens for a pointer only. */
const TOOLTIP = 'react-activity-calendar__tooltip';

/**
 * Room for the active day's outline, which the scroll container would clip. The
 * negative margin keeps the squares aligned with what is around the grid.
 */
const OUTLINE_ROOM = '4px';

const squareSelector = (date: string) => `rect[data-date="${date}"]`;

/** Reached by class because the calendar takes no props for its inner elements. */
const scrollContainerIn = (root: RefObject<HTMLElement | null>) =>
  root.current!.querySelector(`.${SCROLL_CONTAINER}`)!;

interface ActiveDayTooltipProps {
  root: RefObject<HTMLElement | null>;
  date: string;
  label: string;
}

const ActiveDayTooltip = ({ root, date, label }: ActiveDayTooltipProps) => (
  <Popper
    open
    placement="top"
    popperOptions={{ strategy: 'fixed' }}
    modifiers={[{ name: 'offset', options: { offset: [0, 6] } }]}
    className={TOOLTIP}
    sx={{
      pointerEvents: 'none',
      // Set by Popper once the square is scrolled out of the grid.
      '&[data-popper-reference-hidden]': { visibility: 'hidden' },
    }}
    anchorEl={() => {
      const scroller = scrollContainerIn(root);
      return {
        // Looked up each time, as the calendar replaces its squares when its
        // lazy tooltip loads.
        getBoundingClientRect: () =>
          (scroller.querySelector(squareSelector(date)) ?? scroller).getBoundingClientRect(),
        contextElement: scroller.querySelector('svg')!,
      };
    }}
  >
    {label}
  </Popper>
);

interface ActivityDayListboxProps {
  /** Every day of the window, oldest first. */
  days: readonly Activity[];
  /** What the whole grid says, in one line. */
  summary: string;
  labelOf: (day: Activity) => string;
  blockSize: number;
  /** The calendar, its squares drawn as options. */
  children: ReactNode;
}

/**
 * Makes the calendar's scroll container a listbox of its days: one tab stop
 * that reads as the summary, with the arrow keys moving between the days.
 *
 * The active day lives here so that a key press does not redraw the calendar.
 */
export const ActivityDayListbox = ({
  days,
  summary,
  labelOf,
  blockSize,
  children,
}: ActivityDayListboxProps) => {
  const root = useRef<HTMLDivElement>(null);
  const reveal = (day: Activity) =>
    scrollContainerIn(root)
      .querySelector(squareSelector(day.date))!
      .scrollIntoView({ block: 'nearest', inline: 'nearest' });
  const { activeDay, focused, tooltipOpen, handlers } = useDayNavigation(days, reveal);
  const activeDate = activeDay.date;

  const showActiveOrLatestWeeks = useEffectEvent(() => {
    const scroller = scrollContainerIn(root);
    if (focused) reveal(activeDay);
    else scroller.scrollLeft = scroller.scrollWidth;
  });
  // A frame late because the grid is still being laid out on the first pass.
  useEffect(() => {
    const frame = requestAnimationFrame(showActiveOrLatestWeeks);
    return () => cancelAnimationFrame(frame);
  }, [days, blockSize]);

  useEffect(() => {
    const scroller = scrollContainerIn(root);
    scroller.setAttribute('role', 'listbox');
    scroller.setAttribute('tabindex', '0');
    // Chromium ignores an option's role unless every element between it and the listbox is presentational.
    scroller
      .querySelectorAll('svg, g')
      .forEach((wrapper) => wrapper.setAttribute('role', 'presentation'));
    scroller.querySelector(`.${MONTH_LABELS}`)?.setAttribute('aria-hidden', 'true');
  }, [days]);

  useEffect(() => {
    const scroller = scrollContainerIn(root);
    scroller.setAttribute('aria-label', summary);
    scroller.setAttribute(
      'aria-activedescendant',
      scroller.querySelector(squareSelector(activeDate))!.id
    );
  }, [summary, activeDate, days]);

  return (
    <Box
      ref={root}
      {...handlers}
      sx={{
        mx: `-${OUTLINE_ROOM}`,
        [`& .${SCROLL_CONTAINER}`]: {
          px: OUTLINE_ROOM,
          paddingBottom: 1,
          scrollPaddingInline: `${blockSize * 2}px`,
          // The active day's square carries the outline instead.
          outline: 'none',
        },
        [`& .${FOOTER}`]: { px: OUTLINE_ROOM },
        ...(focused && {
          [`& ${squareSelector(activeDate)}`]: {
            outline: '2px solid',
            outlineColor: 'primary.main',
            outlineOffset: '1px',
          },
        }),
      }}
    >
      {children}
      {tooltipOpen && (
        <ActiveDayTooltip
          key={activeDate}
          root={root}
          date={activeDate}
          label={labelOf(activeDay)}
        />
      )}
    </Box>
  );
};
