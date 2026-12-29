import { last } from 'lodash';
import { useState, type FocusEvent, type KeyboardEvent } from 'react';
import type { Activity } from 'react-activity-calendar';

/** Where the keyboard is, and whether it shows the active day's tooltip. */
type KeyboardFocus = 'elsewhere' | 'onDay' | 'onDayTooltipDismissed';

/** How many days each arrow moves: a column of the grid is a week, read downwards. */
const DAYS_MOVED: Partial<Record<string, number>> = {
  ArrowUp: -1,
  ArrowDown: 1,
  ArrowLeft: -7,
  ArrowRight: 7,
};

const hasModifier = (event: KeyboardEvent) =>
  event.altKey || event.ctrlKey || event.metaKey || event.shiftKey;

/**
 * Moves an active day through `days` with the keyboard. It is the last day until
 * the user moves it. `reveal` is called with each day the keyboard lands on.
 */
export const useDayNavigation = (days: readonly Activity[], reveal: (day: Activity) => void) => {
  const [movedTo, setMovedTo] = useState<string | null>(null);
  const [focus, setFocus] = useState<KeyboardFocus>('elsewhere');
  const lastDay = last(days)!;
  const activeDay = days.find((day) => day.date === movedTo) ?? lastDay;

  const destination = (key: string): Activity | undefined => {
    if (key === 'Home') return days[0];
    if (key === 'End') return lastDay;
    const moved = DAYS_MOVED[key];
    return moved === undefined ? undefined : (days[days.indexOf(activeDay) + moved] ?? activeDay);
  };

  return {
    activeDay,
    focused: focus !== 'elsewhere',
    tooltipOpen: focus === 'onDay',
    handlers: {
      onFocus: (event: FocusEvent) => {
        // A click focuses the grid too, and must not scroll it.
        if (!event.target.matches(':focus-visible')) return;
        setFocus('onDay');
        reveal(activeDay);
      },
      onBlur: () => setFocus('elsewhere'),
      onKeyDown: (event: KeyboardEvent) => {
        if (hasModifier(event)) return;
        if (event.key === 'Escape' && focus === 'onDay') {
          setFocus('onDayTooltipDismissed');
          return;
        }
        const day = destination(event.key);
        if (!day) return;
        event.preventDefault();
        setMovedTo(day.date);
        setFocus('onDay');
        reveal(day);
      },
    },
  };
};
