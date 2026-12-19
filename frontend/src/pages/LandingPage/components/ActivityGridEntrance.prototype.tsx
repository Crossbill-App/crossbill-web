/* eslint-disable no-restricted-syntax -- prototype copy, never shipped */
/*
 * PROTOTYPE -- throwaway. Three entrance animations for the days of reading the
 * user has not yet seen on this device, switchable with ?variant= on /. The
 * bar at the bottom picks the variant, pretends the grid was last seen N days
 * ago, and replays.
 */
import type { LibraryActivity } from '@/api/generated/model';
import { Box, Button, IconButton, TextField, useTheme } from '@mui/material';
import { keyframes } from '@mui/material/styles';
import { DateTime, Info } from 'luxon';
import {
  cloneElement,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type CSSProperties,
  type ReactElement,
  type SVGAttributes,
} from 'react';
import type { Activity } from 'react-activity-calendar';

const LAST_SEEN_KEY = 'crossbill.prototype.activityGrid.lastSeen';

type Block = ReactElement<SVGAttributes<SVGRectElement>>;

const pop = keyframes`
  0%   { transform: scale(1);    fill: var(--empty); }
  30%  { transform: scale(0.55); fill: var(--empty); }
  55%  { transform: scale(1.55); fill: var(--fill); }
  75%  { transform: scale(0.9);  fill: var(--fill); }
  100% { transform: scale(1);    fill: var(--fill); }
`;

const spin = keyframes`
  0%   { transform: rotate(-300deg) scale(0);   opacity: 0; fill: var(--fill); }
  70%  { transform: rotate(20deg)   scale(1.2); opacity: 1; fill: var(--fill); }
  100% { transform: rotate(0deg)    scale(1);   opacity: 1; fill: var(--fill); }
`;

const bloom = keyframes`
  0%   { transform: scale(1);    fill: var(--empty); filter: drop-shadow(0 0 0 transparent); }
  25%  { transform: scale(0.45); fill: var(--empty); filter: drop-shadow(0 0 0 transparent); }
  60%  { transform: scale(1.4);  fill: var(--fill);  filter: drop-shadow(0 0 5px var(--fill)); }
  100% { transform: scale(1);    fill: var(--fill);  filter: drop-shadow(0 0 0 transparent); }
`;

interface Plan {
  /** Delay per new day, in ms. */
  delays: Map<string, number>;
  /** Length of one square's animation, in ms, where it differs from the variant's. */
  duration?: number;
  total: number;
}

interface VariantSpec {
  key: string;
  name: string;
  animation: string;
  plan: (newDays: string[]) => Plan;
}

const epochDay = (iso: string) => Math.round(DateTime.fromISO(iso).toSeconds() / 86400);

const weekStart = Info.getStartOfWeek() % 7;

/** Column and row of a day in the grid, up to a constant column offset. */
const cell = (iso: string) => {
  const row = ((DateTime.fromISO(iso).weekday % 7) - weekStart + 7) % 7;
  return { col: (epochDay(iso) - row) / 7, row };
};

const VARIANTS: VariantSpec[] = [
  {
    key: 'bloom',
    name: 'Bloom, left to right',
    animation: `${bloom} 700ms ease-out both`,
    plan: (newDays) => {
      if (!newDays.length) return { delays: new Map(), total: 0 };
      // A wave down each column and on to the next: the column plus a seventh
      // per row, so the front leans like a diagonal.
      const position = (date: string) => {
        const c = cell(date);
        return c.col + c.row / 7;
      };
      const first = position(newDays[0]);
      const span = position(newDays[newDays.length - 1]) - first + 1;
      // The sweep grows with the square root of the weeks covered, so a long
      // absence plays faster per week than a short one: 1 week 0.25 s,
      // 4 weeks 0.5 s, a quarter 0.9 s, a year 1.8 s.
      const sweep = 250 * Math.sqrt(span);
      const duration = Math.round(Math.max(380, 700 - 8 * span));
      const delays = new Map(
        newDays.map((date) => [date, Math.round(((position(date) - first) / span) * sweep)])
      );
      return { delays, duration, total: Math.round(sweep + duration) };
    },
  },
  {
    key: 'pop',
    name: 'Pop-pop-pop',
    animation: `${pop} 480ms cubic-bezier(.3,.7,.4,1) both`,
    plan: (newDays) => {
      const step = Math.min(140, 2000 / Math.max(newDays.length, 1));
      return {
        delays: new Map(newDays.map((date, i) => [date, Math.round(i * step)])),
        total: newDays.length * step + 480,
      };
    },
  },
  {
    key: 'spin',
    name: 'Spin into place',
    animation: `${spin} 900ms cubic-bezier(.2,.8,.3,1) both`,
    plan: (newDays) => {
      // A slight left-to-right sweep with jitter so they don't move as one sheet.
      const first = newDays.length ? cell(newDays[0]).col : 0;
      const delays = new Map(
        newDays.map((date) => [
          date,
          Math.round((cell(date).col - first) * 25 + Math.random() * 220),
        ])
      );
      return { delays, total: Math.max(0, ...delays.values()) + 900 };
    },
  },
];

const readVariant = () => {
  const key = new URLSearchParams(window.location.search).get('variant');
  return Math.max(
    0,
    VARIANTS.findIndex((variant) => variant.key === key)
  );
};

const today = () => DateTime.now().toISODate();

/** Days since the stored date, or null when the grid was never seen here. */
const storedDaysAgo = (): number | null => {
  const stored = localStorage.getItem(LAST_SEEN_KEY);
  if (!stored) return null;
  return Math.round(DateTime.now().startOf('day').diff(DateTime.fromISO(stored), 'days').days);
};

export const useActivityGridEntrance = (activity: LibraryActivity | null | undefined) => {
  const theme = useTheme();
  const [variantIndex, setVariantIndex] = useState(readVariant);
  const [daysAgo, setDaysAgo] = useState<number | null>(storedDaysAgo);
  const [replay, setReplay] = useState(0);
  const variant = VARIANTS[variantIndex];

  useEffect(() => {
    localStorage.setItem(LAST_SEEN_KEY, today());
  }, []);

  const newDays = useMemo(() => {
    const since = daysAgo === null ? null : DateTime.now().minus({ days: daysAgo }).toISODate();
    return (activity?.days ?? [])
      .filter((day) => day.level > 0 && (since === null || day.date > since))
      .map((day) => day.date)
      .sort();
  }, [activity, daysAgo]);

  const plan = useMemo(() => variant.plan(newDays), [variant, newDays]);

  const decorateBlock = useCallback(
    (block: Block, day: Activity): ReactElement => {
      const delay = plan.delays.get(day.date);
      if (delay === undefined) return block;
      return cloneElement(block, {
        className: 'entrance',
        style: {
          ...block.props.style,
          '--fill': block.props.fill,
          animationDelay: `${delay}ms`,
          ...(plan.duration && { animationDuration: `${plan.duration}ms` }),
        } as CSSProperties,
      });
    },
    [plan]
  );

  const select = (index: number) => {
    const next = (index + VARIANTS.length) % VARIANTS.length;
    const url = new URL(window.location.href);
    url.searchParams.set('variant', VARIANTS[next].key);
    window.history.replaceState(window.history.state, '', url);
    setVariantIndex(next);
    setReplay((n) => n + 1);
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (target.closest('input, textarea, [contenteditable]')) return;
      if (event.key === 'ArrowLeft') select(variantIndex - 1);
      if (event.key === 'ArrowRight') select(variantIndex + 1);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  const sx = {
    '--empty': theme.customColors.activityGrid.empty,
    '& rect.entrance': {
      transformBox: 'fill-box',
      transformOrigin: 'center',
      animation: variant.animation,
    },
  };

  const bar = import.meta.env.DEV ? (
    <Box
      sx={{
        position: 'fixed',
        bottom: 16,
        left: '50%',
        transform: 'translateX(-50%)',
        zIndex: 2000,
        display: 'flex',
        alignItems: 'center',
        gap: 1.5,
        px: 2,
        py: 0.5,
        borderRadius: 99,
        bgcolor: '#111',
        color: '#fff',
        boxShadow: 6,
        fontSize: 14,
        fontFamily: 'system-ui, sans-serif',
        '& .MuiInputBase-root': { color: '#fff', fontSize: 14 },
        '& fieldset': { borderColor: '#666' },
      }}
    >
      <IconButton size="small" sx={{ color: '#fff' }} onClick={() => select(variantIndex - 1)}>
        ◀
      </IconButton>
      <Box sx={{ minWidth: 170, textAlign: 'center' }}>
        {variantIndex + 1} — {variant.name}
      </Box>
      <IconButton size="small" sx={{ color: '#fff' }} onClick={() => select(variantIndex + 1)}>
        ▶
      </IconButton>
      <Box sx={{ width: 1, alignSelf: 'stretch', bgcolor: '#444' }} />
      last seen
      <TextField
        size="small"
        type="number"
        value={daysAgo ?? ''}
        placeholder="never"
        onChange={(event) => {
          const value = event.target.value;
          setDaysAgo(value === '' ? null : Math.max(0, Number(value)));
          setReplay((n) => n + 1);
        }}
        sx={{ width: 80 }}
        slotProps={{ htmlInput: { min: 0 } }}
      />
      days ago · {newDays.length} new · {(plan.total / 1000).toFixed(1)} s
      <Button
        size="small"
        variant="contained"
        onClick={() => setReplay((n) => n + 1)}
        sx={{ borderRadius: 99 }}
      >
        Replay
      </Button>
    </Box>
  ) : null;

  return { decorateBlock, sx, replayKey: `${variant.key}-${replay}`, bar };
};
