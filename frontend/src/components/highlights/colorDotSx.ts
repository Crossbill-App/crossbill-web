import { darken } from '@mui/material';

/** A Color as a filled circle, `size` pixels across, that stands out from the page. */
export const colorDotSx = (color: string, size: number) => ({
  width: size,
  height: size,
  borderRadius: '50%',
  backgroundColor: color,
  // Dark enough for 3:1 against the page, also inside a translucent parent.
  border: `1px solid ${darken(color, 0.4)}`,
  flexShrink: 0,
});
