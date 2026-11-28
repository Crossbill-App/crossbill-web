import type { ReactNode } from 'react';
import { ErrorBoundary } from 'react-error-boundary';

/**
 * Dialog content the rest does not depend on: it loads with the dialog, but a
 * failed load leaves it out instead of replacing the whole dialog with an error.
 */
export const OptionalContent = ({ children }: { children: ReactNode }) => (
  <ErrorBoundary fallback={null}>{children}</ErrorBoundary>
);
