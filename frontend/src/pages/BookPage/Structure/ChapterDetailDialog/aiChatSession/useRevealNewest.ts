import { dialogContentClasses } from '@mui/material';
import { findLast } from 'lodash';
import { type RefObject, useLayoutEffect } from 'react';

/** The least space, in pixels, between a revealed entry and each edge of the view. */
const MARGIN = { top: 16, bottom: 24 };

const USER_SCROLL_EVENTS = ['wheel', 'touchmove', 'pointerdown', 'keydown'];

/**
 * Scrolls the last entry of `listRef` that is not empty into view whenever `newest` changes, or
 * its beginning when it is taller than the view. The dialog's content grows to its new height
 * over several frames, so the scroll follows it until it has grown or the user takes over. Input
 * tells that, not a moved scroll position: the browser moves that too when the content shrinks.
 */
export const useRevealNewest = (listRef: RefObject<HTMLElement | null>, newest: number) => {
  useLayoutEffect(() => {
    const entry = findLast(listRef.current?.children, (child) => child.hasChildNodes());
    const view = entry?.closest(`.${dialogContentClasses.root}`);
    const content = view?.firstElementChild;
    if (!entry || !view || !content) return;

    const following = new AbortController();
    const observer = new ResizeObserver(() => {
      const entryBox = entry.getBoundingClientRect();
      const viewBox = view.getBoundingClientRect();
      const distance = Math.min(
        entryBox.bottom + MARGIN.bottom - viewBox.bottom,
        entryBox.top - MARGIN.top - viewBox.top
      );
      if (distance > 0) view.scrollTop += distance;
      const hasGrown = content.scrollHeight <= content.clientHeight + 1;
      if (hasGrown) following.abort();
    });
    observer.observe(content);

    const { signal } = following;
    signal.addEventListener('abort', () => observer.disconnect());
    USER_SCROLL_EVENTS.forEach((event) =>
      view.addEventListener(event, () => following.abort(), { passive: true, signal })
    );
    return () => following.abort();
  }, [listRef, newest]);
};
