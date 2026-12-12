import { WithheldIcon } from '@/theme/Icons.tsx';
import { Chip, Tooltip } from '@mui/material';
import { useTranslation } from 'react-i18next';

interface WithheldChipProps {
  withheld: boolean | undefined;
  size?: 'small' | 'medium';
}

export const WithheldChip = ({ withheld, size = 'small' }: WithheldChipProps) => {
  const { t } = useTranslation();

  if (!withheld) {
    return null;
  }

  return (
    <Tooltip title={t('book.common.withheld.tooltip')}>
      <Chip
        variant="outlined"
        icon={<WithheldIcon />}
        sx={{
          color: 'text.secondary',
          borderColor: 'divider',
          fontWeight: 500,
          paddingLeft: '8px',
          fontSize: size === 'small' ? '0.7rem' : '0.8rem',
          height: size === 'small' ? 22 : 26,
          '& .MuiChip-icon': {
            color: 'text.secondary',
            fontSize: size === 'small' ? 14 : 16,
          },
        }}
      />
    </Tooltip>
  );
};
