import { RetryIcon } from '@/theme/Icons.tsx';
import { Alert, Box, Button, CircularProgress } from '@mui/material';
import { useTranslation } from 'react-i18next';

interface AIChatSessionErrorProps {
  error: string | null;
  isCreating: boolean;
  onRetry: () => void;
}

export const AIChatSessionError = ({ error, isCreating, onRetry }: AIChatSessionErrorProps) => {
  const { t } = useTranslation();

  if (isCreating) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', mt: 4 }}>
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return (
      <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', mt: 4, gap: 2 }}>
        <Alert severity="error" sx={{ width: '100%', maxWidth: 400 }}>
          {error}
        </Alert>
        <Button variant="outlined" startIcon={<RetryIcon />} onClick={onRetry}>
          {t('common.actions.tryAgain')}
        </Button>
      </Box>
    );
  }

  return null;
};
