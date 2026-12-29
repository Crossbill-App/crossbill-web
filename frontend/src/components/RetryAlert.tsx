import { Alert, Button, type SxProps, type Theme } from '@mui/material';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

interface RetryAlertProps {
  /** What failed. */
  children: ReactNode;
  onRetry: () => void;
  retrying?: boolean;
  sx?: SxProps<Theme>;
}

/** A failed load, in the place of what it would have shown, with a way to try it again. */
export const RetryAlert = ({ children, onRetry, retrying = false, sx }: RetryAlertProps) => {
  const { t } = useTranslation();

  return (
    <Alert
      severity="error"
      sx={sx}
      action={
        <Button color="inherit" size="small" onClick={onRetry} loading={retrying}>
          {t('common.actions.tryAgain')}
        </Button>
      }
    >
      {children}
    </Alert>
  );
};
