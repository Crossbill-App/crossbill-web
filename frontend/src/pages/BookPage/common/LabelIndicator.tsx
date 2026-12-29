import type { HighlightLabel } from '@/api/generated/model';
import { colorName, getContrastColor } from '@/utils/colorUtils.ts';
import { Box, Chip, darken, Tooltip } from '@mui/material';
import { useTranslation } from 'react-i18next';

interface LabelIndicatorProps {
  label: HighlightLabel | null | undefined;
  onClick?: (event: React.MouseEvent<HTMLElement>) => void;
  size?: 'small' | 'medium';
}

export const LabelIndicator = ({ label, onClick, size = 'small' }: LabelIndicatorProps) => {
  const { t } = useTranslation();

  if (!label) {
    return null;
  }

  const isClickable = !!onClick;
  const dotSize = size === 'small' ? 10 : 14;

  if (label.text) {
    return (
      <Chip
        label={label.text}
        onClick={onClick}
        sx={{
          backgroundColor: label.color_code,
          color: getContrastColor(label.color_code),
          fontWeight: 500,
          fontSize: size === 'small' ? '0.7rem' : '0.8rem',
          height: size === 'small' ? 22 : 26,
          cursor: isClickable ? 'pointer' : 'default',
          '&:hover': isClickable ? { opacity: 0.85 } : {},
        }}
      />
    );
  }

  const dotSx = {
    width: dotSize,
    height: dotSize,
    borderRadius: '50%',
    backgroundColor: label.color_code,
    // Dark enough for 3:1 against the page, also inside a translucent parent.
    border: `1px solid ${darken(label.color_code, 0.4)}`,
    flexShrink: 0,
  };

  if (isClickable) {
    return (
      <Box
        component="button"
        onClick={onClick}
        aria-label={t('book.common.labelIndicator.changeColour')}
        tabIndex={0}
        sx={{
          ...dotSx,
          padding: 0,
          cursor: 'pointer',
          transition: 'transform 0.15s',
          '&:hover': { transform: 'scale(1.3)' },
        }}
      />
    );
  }

  const name = colorName(label.color);

  return (
    <Tooltip title={name}>
      <Box component="span" role="img" aria-label={name} sx={{ ...dotSx, cursor: 'default' }} />
    </Tooltip>
  );
};
