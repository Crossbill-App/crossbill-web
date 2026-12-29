import { HighlightsIcon } from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes.ts';
import { clampToLines } from '@/utils/clampToLines.ts';
import { Box, Typography } from '@mui/material';

/** The passage a card's content was made from, in small print below that content. */
export const SourceHighlight = ({ text }: { text: string }) => (
  <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 0.5 }}>
    <HighlightsIcon
      sx={{
        fontSize: ICON_SIZE.inline,
        color: 'text.disabled',
        mt: 0.25,
        flexShrink: 0,
      }}
    />
    <Typography
      variant="caption"
      sx={{
        color: 'text.secondary',
        fontStyle: 'italic',
        ...clampToLines(2),
        lineHeight: 1.4,
      }}
    >
      {text}
    </Typography>
  </Box>
);
