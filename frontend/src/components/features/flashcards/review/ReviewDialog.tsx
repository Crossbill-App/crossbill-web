import {
  getRecordFlashcardReviewMutationKey,
  getSetFlashcardStatusMutationKey,
  useRecordFlashcardReview,
  useSetFlashcardStatus,
} from '@/api/generated/flashcards/flashcards.ts';
import type { FlashcardReviewRequestRating } from '@/api/generated/model';
import { Spinner } from '@/components/animations/Spinner.tsx';
import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { CommonDialogTitle } from '@/components/dialogs/CommonDialogTitle.tsx';
import { ProgressBar } from '@/components/dialogs/ProgressBar.tsx';
import { EmptyStateText } from '@/components/EmptyStateText.tsx';
import { useSnackbar } from '@/context/SnackbarContext.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useRecordAnalyticsEventOnShow } from '@/lib/analytics.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { FlashcardDialog } from '@/pages/BookPage/Flashcards/FlashcardDialog.tsx';
import { tabularNums } from '@/theme/theme.ts';
import { Alert, Box, Button, Typography } from '@mui/material';
import { useIsMutating } from '@tanstack/react-query';
import type { AxiosError } from 'axios';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { DoneButton } from './DoneButton.tsx';
import { FlashcardUnderReview } from './FlashcardUnderReview.tsx';
import { loadCrossbillPinecone } from './loadCrossbillPinecone.ts';
import { ReviewFinished } from './ReviewFinished.tsx';
import { ReviewStage } from './ReviewStage.tsx';
import { useReviewKeys } from './useReviewKeys.ts';
import { useReviewQueue, type QueuedFlashcard } from './useReviewQueue.ts';

const hasLeftReview = (error: unknown) =>
  [404, 409].includes((error as AxiosError).response?.status ?? 0);

const AllCaughtUp = ({ onDone }: { onDone: () => void }) => {
  const { t } = useTranslation();

  return (
    <Box sx={{ textAlign: 'center', pt: 4 }}>
      <Typography variant="sectionTitle" component="h2">
        {t('review.done.title')}
      </Typography>
      <EmptyStateText variant="page">{t('review.done.message')}</EmptyStateText>
      <DoneButton onClick={onDone} />
    </Box>
  );
};

/** Where a Review was opened: a Book's flashcards page reviews that Book, the landing page every Book. */
type ReviewOpenedFrom = { page: 'flashcards_page'; bookId: number } | { page: 'landing_page' };

interface ReviewDialogProps {
  openedFrom: ReviewOpenedFrom;
  onClose: () => void;
}

export const ReviewDialog = ({ openedFrom, onClose }: ReviewDialogProps) => {
  const bookId = openedFrom.page === 'flashcards_page' ? openedFrom.bookId : undefined;
  const { t } = useTranslation();
  const { showSnackbar } = useSnackbar();
  const mutationErrorHandler = useMutationErrorHandler();
  const cache = useCacheEvents();
  const queue = useReviewQueue(bookId);
  const { current } = queue;
  const [revealedId, setRevealedId] = useState<number | null>(null);
  const [editing, setEditing] = useState<QueuedFlashcard | null>(null);
  const [ratings, setRatings] = useState<ReadonlyMap<number, FlashcardReviewRequestRating>>(
    new Map()
  );
  const revealed = current !== null && revealedId === current.id;
  const review = { opened_from: openedFrom.page, book_id: bookId ?? null };
  useRecordAnalyticsEventOnShow({ name: 'review_opened', ...review });
  // A card leaves the queue before its rating or suspend is answered, so the
  // finished screen counts once none is in flight, and never when nothing was due.
  const settling =
    useIsMutating({ mutationKey: getRecordFlashcardReviewMutationKey() }) +
    useIsMutating({ mutationKey: getSetFlashcardStatusMutationKey() });
  const [finished, setFinished] = useState(false);
  if (queue.isDone && queue.position > 1 && settling === 0 && !finished) setFinished(true);
  useRecordAnalyticsEventOnShow(finished ? { name: 'review_finished', ...review } : null);

  const restoreUnlessGone = (flashcardId: number, error: unknown) => {
    if (!hasLeftReview(error)) queue.restore(flashcardId);
  };

  const recordReview = useRecordFlashcardReview({
    mutation: {
      onError: (error, { flashcardId }) => {
        setRatings((rated) => new Map([...rated].filter(([id]) => id !== flashcardId)));
        restoreUnlessGone(flashcardId, error);
        mutationErrorHandler(t('review.errors.rating'))(error);
      },
    },
  });

  const setStatus = useSetFlashcardStatus({
    mutation: {
      onSuccess: (flashcard) => {
        cache.flashcardsChanged(flashcard.book_id, flashcard.note_id ?? undefined);
        if (flashcard.status === 'active') {
          queue.restore(flashcard.id);
          return;
        }
        showSnackbar(t('review.suspended.message'), 'info', {
          label: t('review.suspended.undo'),
          onClick: () =>
            setStatus.mutate({ flashcardId: flashcard.id, data: { status: 'active' } }),
        });
      },
      onError: (error, { flashcardId, data }) => {
        const suspending = data.status === 'suspended';
        if (suspending) restoreUnlessGone(flashcardId, error);
        mutationErrorHandler(
          t(suspending ? 'review.errors.suspend' : 'flashcards.errors.unsuspend')
        )(error);
      },
    },
  });

  const rate = (rating: FlashcardReviewRequestRating) => {
    if (!current) return;
    // The finished screen retries the load itself, so a failure here is moot.
    loadCrossbillPinecone().catch(() => undefined);
    setRatings((rated) => new Map(rated).set(current.id, rating));
    queue.remove(current.id);
    recordReview.mutate({
      flashcardId: current.id,
      data: { rating, reviewed_at: new Date().toISOString() },
    });
  };

  const suspend = () => {
    if (!current) return;
    queue.remove(current.id);
    setStatus.mutate({ flashcardId: current.id, data: { status: 'suspended' } });
  };

  const reveal = () => {
    if (current) setRevealedId(current.id);
  };

  const close = () => {
    cache.dueFlashcardsReviewed();
    onClose();
  };

  useReviewKeys({
    enabled: current !== null && editing === null,
    revealed,
    onReveal: reveal,
    onRate: rate,
  });

  const body = () => {
    if (queue.isLoadError) {
      return (
        <Alert
          severity="error"
          action={
            <Button color="inherit" size="small" onClick={queue.retry}>
              {t('common.actions.tryAgain')}
            </Button>
          }
        >
          {t('review.dialog.loadError')}
        </Alert>
      );
    }
    if (queue.isDone) {
      return (
        <ReviewStage stepKey="finished">
          {ratings.size > 0 ? (
            <ReviewFinished ratings={[...ratings.values()]} onDone={close} />
          ) : (
            <AllCaughtUp onDone={close} />
          )}
        </ReviewStage>
      );
    }
    if (!current) return <Spinner />;

    return (
      <ReviewStage stepKey={String(current.id)}>
        <FlashcardUnderReview
          flashcard={current}
          revealed={revealed}
          onReveal={reveal}
          onRate={rate}
          onEdit={() => setEditing(current)}
          onSuspend={suspend}
        />
      </ReviewStage>
    );
  };

  return (
    <CommonDialog
      open
      onClose={close}
      headerElement={
        queue.total > 0 && (
          <ProgressBar
            currentIndex={Math.min(queue.position, queue.total) - 1}
            totalCount={queue.total}
          />
        )
      }
      title={
        <CommonDialogTitle>
          {t('review.dialog.title')}
          {current && (
            <Typography
              component="span"
              variant="body2"
              sx={{ ml: 2, color: 'text.secondary', ...tabularNums }}
            >
              {t('review.dialog.position', { position: queue.position, total: queue.total })}
            </Typography>
          )}
        </CommonDialogTitle>
      }
    >
      <Box sx={{ py: 3 }}>{body()}</Box>

      {editing && (
        <FlashcardDialog
          bookId={editing.book_id}
          target={{ mode: 'edit', flashcard: { ...editing, highlight: null } }}
          onClose={() => setEditing(null)}
          onDeleted={() => queue.remove(editing.id)}
        />
      )}
    </CommonDialog>
  );
};
