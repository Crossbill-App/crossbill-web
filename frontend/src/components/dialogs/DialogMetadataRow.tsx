import { Box, type SxProps, type Theme } from '@mui/material';
import type { ReactNode } from 'react';

interface DialogMetadataRowProps {
  /** Metadata on the left: a date, a label, tags. */
  children: ReactNode;
  /** Right-aligned, usually a `DialogToolbar`. */
  actions: ReactNode;
  sx?: SxProps<Theme>;
}

/**
 * An entity dialog's metadata line with its actions beside it. When both don't
 * fit, as on a phone, the actions wrap onto their own line below instead of
 * squeezing the metadata into a narrow column.
 */
export const DialogMetadataRow = ({ children, actions, sx }: DialogMetadataRowProps) => (
  <Box
    sx={[
      {
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        columnGap: 2,
        rowGap: 1,
      },
      ...(Array.isArray(sx) ? sx : [sx]),
    ]}
  >
    {children}
    <Box sx={{ ml: 'auto' }}>{actions}</Box>
  </Box>
);
