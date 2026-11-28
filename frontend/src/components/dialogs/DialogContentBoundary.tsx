import { Spinner } from '@/components/animations/Spinner.tsx';
import { Alert, Button } from '@mui/material';
import { QueryErrorResetBoundary } from '@tanstack/react-query';
import { Suspense, type Key, type ReactNode } from 'react';
import { ErrorBoundary } from 'react-error-boundary';
import { useTranslation } from 'react-i18next';

interface DialogContentBoundaryProps {
  children: ReactNode;
  /** Changing it clears a shown error, so paging to another entity tries again. */
  contentKey?: Key;
  errorMessage?: string;
}

/**
 * Holds a dialog's content back until every query inside it has data, and
 * turns a failed one into an error with a retry instead of the route's error page.
 */
export const DialogContentBoundary = ({
  children,
  contentKey,
  errorMessage,
}: DialogContentBoundaryProps) => {
  const { t } = useTranslation();

  return (
    <QueryErrorResetBoundary>
      {({ reset }) => (
        <ErrorBoundary
          onReset={reset}
          resetKeys={[contentKey]}
          fallbackRender={({ resetErrorBoundary }) => (
            <Alert
              severity="error"
              sx={{ my: 2 }}
              action={
                <Button color="inherit" size="small" onClick={resetErrorBoundary}>
                  {t('common.actions.tryAgain')}
                </Button>
              }
            >
              {errorMessage ?? t('components.commonDialog.loadError')}
            </Alert>
          )}
        >
          <Suspense fallback={<Spinner />}>{children}</Suspense>
        </ErrorBoundary>
      )}
    </QueryErrorResetBoundary>
  );
};
