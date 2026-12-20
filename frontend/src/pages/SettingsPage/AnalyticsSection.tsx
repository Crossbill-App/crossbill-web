import {
  getGetAnalyticsConsentQueryKey,
  useGetAnalyticsConsent,
  useGrantAnalyticsConsent,
  useWithdrawAnalyticsConsent,
} from '@/api/generated/analytics/analytics.ts';
import type { AnalyticsConsentResponse } from '@/api/generated/model';
import { FormErrorAlert } from '@/components/FormErrorAlert.tsx';
import { ConfirmationDialog } from '@/components/dialogs/ConfirmationDialog.tsx';
import { SectionTitle } from '@/components/typography/SectionTitle.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { Box, FormControlLabel, Switch, Typography } from '@mui/material';
import { useQueryClient } from '@tanstack/react-query';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

export const AnalyticsSection = () => {
  const { t } = useTranslation();
  const titleId = useId();
  const queryClient = useQueryClient();
  const mutationErrorHandler = useMutationErrorHandler();
  const [confirmingWithdraw, setConfirmingWithdraw] = useState(false);
  const { data: consent, isError } = useGetAnalyticsConsent();

  const storeConsent = (stored: AnalyticsConsentResponse) =>
    queryClient.setQueryData(getGetAnalyticsConsentQueryKey(), stored);

  const grant = useGrantAnalyticsConsent({
    mutation: {
      onSuccess: storeConsent,
      onError: mutationErrorHandler(t('settings.analytics.grantFailed')),
    },
  });

  const withdraw = useWithdrawAnalyticsConsent({
    mutation: {
      onSuccess: () => storeConsent({ granted_at: null }),
      onError: mutationErrorHandler(t('settings.analytics.withdrawFailed')),
      onSettled: () => setConfirmingWithdraw(false),
    },
  });

  return (
    <Box component="section" aria-labelledby={titleId} sx={{ mt: 6 }}>
      <SectionTitle id={titleId} showDivider>
        {t('settings.analytics.title')}
      </SectionTitle>
      <Typography variant="body2" sx={{ mb: 2, color: 'text.secondary' }}>
        {t('settings.analytics.description')}
      </Typography>

      <FormErrorAlert message={isError ? t('settings.analytics.loadFailed') : undefined} />

      <FormControlLabel
        label={t('settings.analytics.switchLabel')}
        disabled={!consent || grant.isPending || withdraw.isPending}
        control={
          <Switch
            checked={consent?.granted_at != null}
            onChange={(_, on) => (on ? grant.mutate() : setConfirmingWithdraw(true))}
          />
        }
        sx={{ ml: 0 }}
      />

      <ConfirmationDialog
        open={confirmingWithdraw}
        onClose={() => setConfirmingWithdraw(false)}
        onConfirm={() => withdraw.mutate()}
        message={t('settings.analytics.withdrawConfirm.message')}
        confirmText={t('settings.analytics.withdrawConfirm.confirm')}
        confirmColor="error"
        isLoading={withdraw.isPending}
      />
    </Box>
  );
};
