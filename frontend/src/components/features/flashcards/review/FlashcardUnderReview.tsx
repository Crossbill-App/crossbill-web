import type { FlashcardReviewRequestRating } from '@/api/generated/model';
import { Eyebrow } from '@/components/typography/Eyebrow.tsx';
import { HighlightQuote } from '@/pages/BookPage/common/HighlightContent.tsx';
import { EditIcon, NotesIcon, SuspendIcon } from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes.ts';
import { COARSE_POINTER_QUERY } from '@/theme/theme.ts';
import { Box, Button, Divider, Typography } from '@mui/material';
import { motion } from 'motion/react';
import { useTranslation } from 'react-i18next';
import { reviewInterval } from './reviewInterval.ts';
import { RATINGS } from './useReviewKeys.ts';
import type { QueuedFlashcard } from './useReviewQueue.ts';

interface FlashcardUnderReviewProps {
  flashcard: QueuedFlashcard;
  revealed: boolean;
  onReveal: () => void;
  onRate: (rating: FlashcardReviewRequestRating) => void;
  onEdit: () => void;
  onSuspend: () => void;
}

const FlashcardSource = ({ flashcard }: { flashcard: QueuedFlashcard }) => {
  if (flashcard.highlight_text) return <HighlightQuote text={flashcard.highlight_text} />;
  if (!flashcard.note_title) return null;

  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, color: 'text.secondary' }}>
      <NotesIcon sx={{ fontSize: ICON_SIZE.ui }} />
      <Typography variant="body1">{flashcard.note_title}</Typography>
    </Box>
  );
};

const RatingButtons = ({
  flashcard,
  onRate,
}: Pick<FlashcardUnderReviewProps, 'flashcard' | 'onRate'>) => {
  const { t } = useTranslation();

  return (
    <Box
      sx={{
        display: 'grid',
        gridTemplateColumns: { xs: 'repeat(2, 1fr)', sm: 'repeat(4, 1fr)' },
        gap: 1,
      }}
    >
      {RATINGS.map(({ key, rating }) => {
        const interval = reviewInterval(
          Date.parse(flashcard.previews[rating]) - flashcard.fetchedAt
        );
        return (
          <Button
            key={rating}
            variant="outlined"
            aria-keyshortcuts={key}
            onClick={() => onRate(rating)}
            sx={{ flexDirection: 'column', py: 1 }}
          >
            <span>{t(`review.ratings.${rating}`)}</span>
            <Typography component="span" variant="body2" sx={{ color: 'text.secondary' }}>
              {t(`review.interval.${interval.unit}`, { count: interval.count })}
            </Typography>
          </Button>
        );
      })}
    </Box>
  );
};

/** Hidden from screen readers, which read the same keys from each button's `aria-keyshortcuts`. */
const KeyHint = ({ revealed }: Pick<FlashcardUnderReviewProps, 'revealed'>) => {
  const { t } = useTranslation();

  return (
    <Typography
      variant="body2"
      aria-hidden
      sx={{
        color: 'text.secondary',
        flex: { xs: '1 1 100%', sm: 1 },
        [COARSE_POINTER_QUERY]: { display: 'none' },
      }}
    >
      {revealed
        ? t('review.keyHints.rate', {
            first: t('review.ratings.again'),
            last: t('review.ratings.easy'),
          })
        : t('review.keyHints.showAnswer')}
    </Typography>
  );
};

export const FlashcardUnderReview = ({
  flashcard,
  revealed,
  onReveal,
  onRate,
  onEdit,
  onSuspend,
}: FlashcardUnderReviewProps) => {
  const { t } = useTranslation();

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
      <Box>
        <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>
          {flashcard.chapter_name
            ? t('review.flashcard.context', {
                book: flashcard.book_title,
                chapter: flashcard.chapter_name,
              })
            : flashcard.book_title}
        </Typography>
        <Typography variant="h2" component="p">
          {flashcard.question}
        </Typography>
      </Box>

      {revealed && (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, ease: 'easeOut' }}
        >
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
            <Divider />
            <Box>
              <Eyebrow sx={{ mb: 0.5 }}>{t('flashcards.fields.answer')}</Eyebrow>
              <Typography variant="body1">{flashcard.answer}</Typography>
            </Box>
            <FlashcardSource flashcard={flashcard} />
          </Box>
        </motion.div>
      )}

      <Box sx={{ mt: 'auto', display: 'grid' }}>
        {revealed ? (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.2, ease: 'easeInOut' }}
          >
            <RatingButtons flashcard={flashcard} onRate={onRate} />
          </motion.div>
        ) : (
          <Button
            variant="contained"
            size="large"
            aria-keyshortcuts="Space Enter"
            onClick={onReveal}
          >
            {t('review.flashcard.showAnswer')}
          </Button>
        )}
      </Box>

      <Box
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'flex-end',
          gap: 1,
        }}
      >
        <KeyHint revealed={revealed} />
        <Button startIcon={<EditIcon />} onClick={onEdit}>
          {t('common.actions.edit')}
        </Button>
        <Button startIcon={<SuspendIcon />} onClick={onSuspend}>
          {t('review.flashcard.suspend')}
        </Button>
      </Box>
    </Box>
  );
};
