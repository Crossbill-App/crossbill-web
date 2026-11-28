import { Box } from '@mui/material';
import type { ReactNode } from 'react';
import { RECENT_ROW_WIDTH } from './RecentBooks.tsx';

const ASIDE_MIN_WIDTH = 320;

interface DashboardRowProps {
  main: ReactNode;
  aside: ReactNode;
}

/** Two sections side by side from `lg` up; on narrower screens the aside comes first. */
export const DashboardRow = ({ main, aside }: DashboardRowProps) => (
  <Box
    sx={{
      display: 'grid',
      gridTemplateAreas: { xs: '"aside" "main"', lg: '"main aside"' },
      gridTemplateColumns: {
        xs: 'minmax(0, 1fr)',
        lg: `minmax(0, auto) minmax(${ASIDE_MIN_WIDTH}px, 1fr)`,
      },
      columnGap: 6,
      maxWidth: { lg: `${RECENT_ROW_WIDTH}px` },
      alignItems: 'start',
    }}
  >
    <Box sx={{ gridArea: 'main' }}>{main}</Box>
    <Box sx={{ gridArea: 'aside' }}>{aside}</Box>
  </Box>
);
