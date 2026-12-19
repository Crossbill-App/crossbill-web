import { Stack, type SxProps, type Theme } from '@mui/material';
import type { ReactNode } from 'react';

interface CardListProps {
  children: ReactNode;
  sx?: SxProps<Theme>;
  'aria-label'?: string;
  'aria-labelledby'?: string;
}

/** Unstyled `ul` stack for card lists, spaced alike everywhere; render each card inside an `li`. */
export const CardList = ({
  children,
  sx,
  'aria-label': ariaLabel,
  'aria-labelledby': ariaLabelledBy,
}: CardListProps) => (
  <Stack
    component="ul"
    aria-label={ariaLabel}
    aria-labelledby={ariaLabelledBy}
    sx={[{ listStyle: 'none', p: 0, m: 0, gap: 2 }, ...(Array.isArray(sx) ? sx : [sx])]}
  >
    {children}
  </Stack>
);
