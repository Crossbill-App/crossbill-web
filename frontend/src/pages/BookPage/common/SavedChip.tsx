import { SavedIcon } from '@/theme/Icons.tsx';
import { Chip } from '@mui/material';
import { useTranslation } from 'react-i18next';

/** Marks a suggestion the user has saved. */
export const SavedChip = () => {
  const { t } = useTranslation();
  return (
    <Chip
      size="small"
      variant="outlined"
      color="success"
      icon={<SavedIcon />}
      label={t('common.status.saved')}
    />
  );
};
