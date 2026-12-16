import { OptionalContent } from '@/components/dialogs/OptionalContent.tsx';
import { EmptyStateText } from '@/components/EmptyStateText.tsx';
import { Box, Stack } from '@mui/material';
import { lazy, Suspense, type ReactNode } from 'react';

const CrossbillPerched = lazy(() => import('./CrossbillPerched.tsx'));

/**
 * The crossbill waiting above a message, for a page or section that has nothing in it yet.
 * A search or filter that matches nothing gets `EmptyStateText` alone: it comes and goes
 * as the user types.
 */
export const EmptyPage = ({ children }: { children: ReactNode }) => (
  <Stack sx={{ alignItems: 'center', gap: 1.5, py: 4, textAlign: 'center' }}>
    <Box sx={{ width: 88, aspectRatio: '1000 / 860' }}>
      <OptionalContent>
        <Suspense fallback={null}>
          <CrossbillPerched />
        </Suspense>
      </OptionalContent>
    </Box>
    <Box sx={{ maxWidth: 420 }}>
      <EmptyStateText>{children}</EmptyStateText>
    </Box>
  </Stack>
);
