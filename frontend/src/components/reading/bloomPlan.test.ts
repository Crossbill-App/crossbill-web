import { DateTime } from 'luxon';
import { describe, expect, test } from 'vitest';
import { planBloom, type BloomPlan } from './bloomPlan.ts';

/** `count` consecutive days ending on 2026-12-19. */
const daysEndingDec19 = (count: number) =>
  Array.from({ length: count }, (_, i) =>
    DateTime.fromISO('2026-12-19')
      .minus({ days: count - 1 - i })
      .toFormat('yyyy-MM-dd')
  );

const delayOf = (plan: BloomPlan, date: string): number => {
  const delay = plan.delays.get(date);
  if (delay === undefined) throw new Error(`${date} is not in the plan`);
  return delay;
};

describe('planBloom', () => {
  test('plans nothing when no day enters', () => {
    expect(planBloom([]).delays.size).toBe(0);
  });

  test('a single day blooms at once', () => {
    expect(delayOf(planBloom(['2026-12-19']), '2026-12-19')).toBe(0);
  });

  test('the wave starts at the oldest day and reaches each later day later', () => {
    const days = daysEndingDec19(30);
    const plan = planBloom([...days].reverse());

    const delays = days.map((day) => delayOf(plan, day));
    expect(delays[0]).toBe(0);
    delays.slice(1).forEach((delay, i) => expect(delay).toBeGreaterThan(delays[i]));
  });

  test('the wave keeps its pace across the gaps between days read', () => {
    const plan = planBloom(['2026-12-01', '2026-12-08', '2026-12-29']);

    const firstGap = delayOf(plan, '2026-12-08') - delayOf(plan, '2026-12-01');
    const secondGap = delayOf(plan, '2026-12-29') - delayOf(plan, '2026-12-08');
    expect(secondGap).toBeCloseTo(firstGap * 3);
  });

  test('a longer absence sweeps through each week faster', () => {
    const fortnight = daysEndingDec19(14);
    const year = daysEndingDec19(365);

    expect(delayOf(planBloom(year), year[7])).toBeLessThan(
      delayOf(planBloom(fortnight), fortnight[7])
    );
  });

  test('a longer absence blooms each square quicker, down to a floor', () => {
    const durationOver = (count: number) => planBloom(daysEndingDec19(count)).duration;

    expect(durationOver(1)).toBeGreaterThan(durationOver(300));
    expect(durationOver(300)).toBe(durationOver(365));
  });

  test('a year of reading blooms in under two and a half seconds', () => {
    const { duration, delays } = planBloom(daysEndingDec19(365));

    expect(Math.max(...delays.values()) + duration).toBeLessThan(2500);
  });
});
