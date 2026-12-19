/** How the entering days bloom, in milliseconds. */
export interface BloomPlan {
  /** How long each square takes to bloom. */
  duration: number;
  /** When each date's square starts to bloom. */
  delays: ReadonlyMap<string, number>;
}

const SWEEP_PER_ROOT_WEEK = 250;
const LONGEST_BLOOM = 700;
const SHORTEST_BLOOM = 380;
const BLOOM_SHORTENING_PER_WEEK = 8;

const MS_PER_WEEK = 7 * 24 * 60 * 60 * 1000;

// A square's column plus its row / 7 is its day / 7, whatever day the week
// starts on. A `yyyy-MM-dd` date parses as UTC midnight, so no DST shift.
const weekOf = (date: string) => Date.parse(date) / MS_PER_WEEK;

/**
 * A wave from the oldest date to the newest, its pace per week quickening the
 * more weeks it covers.
 */
export const planBloom = (dates: readonly string[]): BloomPlan => {
  const ordered = [...dates].sort();
  if (ordered.length === 0) return { duration: LONGEST_BLOOM, delays: new Map() };

  const first = weekOf(ordered[0]);
  const spanWeeks = weekOf(ordered[ordered.length - 1]) - first + 1;
  const sweep = SWEEP_PER_ROOT_WEEK * Math.sqrt(spanWeeks);

  return {
    duration: Math.max(SHORTEST_BLOOM, LONGEST_BLOOM - BLOOM_SHORTENING_PER_WEEK * spanWeeks),
    delays: new Map(ordered.map((date) => [date, ((weekOf(date) - first) / spanWeeks) * sweep])),
  };
};
