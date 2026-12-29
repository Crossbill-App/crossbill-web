import { colorDotSx } from '@/components/highlights/colorDotSx.ts';
import { Box } from '@mui/material';

/** A label's or a palette colour's colour code, as the small circle that stands for it. */
export const ColorDot = ({ color }: { color: string }) => <Box sx={colorDotSx(color, 8)} />;
