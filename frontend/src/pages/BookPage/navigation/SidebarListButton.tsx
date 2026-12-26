import { Button } from '@mui/material';
import type { ReactNode } from 'react';

interface SidebarListButtonProps {
  onClick: () => void;
  children: ReactNode;
}

/** One entry of a sidebar list that jumps to its place on the page. */
export const SidebarListButton = ({ onClick, children }: SidebarListButtonProps) => (
  <Button
    fullWidth
    disableRipple
    onClick={onClick}
    sx={{
      display: 'flex',
      alignItems: 'start',
      justifyContent: 'flex-start',
      textAlign: 'left',
      gap: 1,
      py: 0.75,
      px: 0.5,
      borderRadius: 0.5,
      cursor: 'pointer',
      transition: 'background-color 0.2s ease',
      '@media (hover: hover)': {
        '&:hover': {
          bgcolor: 'action.hover',
        },
      },
    }}
  >
    {children}
  </Button>
);
