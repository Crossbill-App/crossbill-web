import type { LibraryActivity } from '@/api/generated/model';
import { useAuth } from '@/context/AuthContext.tsx';
import { DateTime } from 'luxon';
import { useEffect, useMemo, useState } from 'react';

/** Where this device remembers the day it last showed a user's activity grid. */
export const lastSeenKey = (userId: number) => `crossbill.activityGrid.lastSeen.${userId}`;

/** The stored day, or null when none is stored or it is not a date. */
const storedLastSeen = (key: string): string | null => {
  try {
    const stored = window.localStorage.getItem(key);
    return stored !== null && DateTime.fromISO(stored).toISODate() === stored ? stored : null;
  } catch {
    return null;
  }
};

const storeLastSeen = (key: string, date: string) => {
  try {
    window.localStorage.setItem(key, date);
  } catch {
    // Storage turned off, or full.
  }
};

/**
 * The days read since this device last showed the grid, all of them if it never
 * has. Remembers today once the grid has been on screen.
 */
export const useUnseenReadingDays = (
  /** `undefined` while it loads. */
  activity: LibraryActivity | null | undefined,
  gridShown: boolean
): readonly string[] => {
  const { user } = useAuth();
  // The dashboard renders only behind the auth gate, which requires a user.
  if (!user) throw new Error('useUnseenReadingDays needs a signed-in user');
  const key = lastSeenKey(user.id);
  // Read once per mount, so a refetch or the write below never changes the answer.
  const [lastSeen] = useState(() => storedLastSeen(key));

  useEffect(() => {
    if (activity !== undefined && gridShown) {
      storeLastSeen(key, DateTime.now().toISODate());
    }
  }, [key, activity, gridShown]);

  return useMemo(
    () =>
      (activity?.days ?? [])
        .filter((day) => day.level > 0 && (lastSeen === null || day.date > lastSeen))
        .map((day) => day.date),
    [activity, lastSeen]
  );
};
