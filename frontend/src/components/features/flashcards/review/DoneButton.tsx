import { Button } from '@mui/material';
import { useTranslation } from 'react-i18next';

export const DoneButton = ({ onClick }: { onClick: () => void }) => {
  const { t } = useTranslation();

  return (
    <Button
      variant="contained"
      size="large"
      onClick={onClick}
      sx={{ width: { xs: '100%', sm: 'auto' }, minWidth: { sm: 200 } }}
    >
      {t('common.actions.done')}
    </Button>
  );
};
