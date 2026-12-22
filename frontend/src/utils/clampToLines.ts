import type { Breakpoint } from '@mui/material';

/** A number of lines; per-breakpoint if an object. */
export type LineCount = number | Partial<Record<Breakpoint, number>>;

/** Clamp text to `lines` rendered lines: a word cap cuts prose mid-word, markdown mid-fence. */
export const clampToLines = (lines: LineCount) => ({
  display: '-webkit-box',
  WebkitLineClamp: lines,
  WebkitBoxOrient: 'vertical' as const,
  overflow: 'hidden',
});
