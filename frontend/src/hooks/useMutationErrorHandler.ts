import { useSnackbar } from '@/context/SnackbarContext.tsx';
import { isAxiosError } from 'axios';

/**
 * Standard failure feedback for mutations: log the error and show the given
 * message in an error snackbar.
 *
 * The message is a whole translated sentence, never an action phrase spliced
 * into a shared template: word order and grammar around the verb differ by
 * language, so a translator needs the full sentence.
 *
 * `refusals` names, by HTTP status, the answers the server gives on purpose.
 * One of those shows its own message and is not logged, as nothing failed.
 *
 * @example
 * ```ts
 * onError: mutationErrorHandler(t('library.uploadEpubFab.failed'), {
 *   409: t('library.uploadEpubFab.alreadyInLibrary'),
 * }),
 * ```
 */
export const useMutationErrorHandler = () => {
  const { showSnackbar } = useSnackbar();

  return (message: string, refusals: Partial<Record<number, string>> = {}) =>
    (error: unknown) => {
      const refusal = isAxiosError(error) ? refusals[error.response?.status ?? 0] : undefined;
      if (refusal) {
        showSnackbar(refusal, 'error');
        return;
      }
      console.error(message, error);
      showSnackbar(message, 'error');
    };
};
