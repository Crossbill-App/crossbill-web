import { useUpdateReadingStage } from '@/api/generated/books/books.ts';
import {
  READING_STAGE_LABELS,
  READING_STAGE_PROGRESSION,
  type ReadingStageValue,
} from '@/components/readingStage/readingStages.ts';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { Box, Chip, Divider, Menu, MenuItem } from '@mui/material';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

interface ReadingStageChipProps {
  bookId: number;
  readingStage: ReadingStageValue | null;
  onMenuOpen: () => void;
  /** The user has set the book to finished; stepping back from reflected does not count. */
  onFinished: () => void;
}

export const ReadingStageChip = ({
  bookId,
  readingStage,
  onMenuOpen,
  onFinished,
}: ReadingStageChipProps) => {
  const { t } = useTranslation();
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);
  const mutationErrorHandler = useMutationErrorHandler();
  const cache = useCacheEvents();

  const { mutate: updateStage, isPending } = useUpdateReadingStage({
    mutation: {
      onSuccess: (_, { data }) => {
        cache.bookChanged(bookId);
        if (data.reading_stage === 'finished' && readingStage !== 'reflected') onFinished();
      },
      onError: mutationErrorHandler(t('reflection.errors.updateReadingStage')),
    },
  });

  const handleSelect = (stage: ReadingStageValue | null) => {
    setAnchorEl(null);
    if (stage === readingStage) return;
    updateStage({ bookId, data: { reading_stage: stage } });
  };

  const abandoned = readingStage === 'did_not_finish';

  return (
    <>
      <Box sx={{ display: 'flex', mt: 1.5 }}>
        <Chip
          label={
            readingStage
              ? READING_STAGE_LABELS[readingStage]
              : t('reflection.readingStageChip.setStage')
          }
          color={readingStage && !abandoned ? 'primary' : 'default'}
          variant={readingStage ? 'filled' : 'outlined'}
          onClick={(event) => {
            onMenuOpen();
            setAnchorEl(event.currentTarget);
          }}
          disabled={isPending}
        />
      </Box>
      <Menu anchorEl={anchorEl} open={Boolean(anchorEl)} onClose={() => setAnchorEl(null)}>
        {READING_STAGE_PROGRESSION.map((stage) => (
          <MenuItem
            key={stage}
            selected={stage === readingStage}
            onClick={() => handleSelect(stage)}
          >
            {READING_STAGE_LABELS[stage]}
          </MenuItem>
        ))}
        <Divider />
        <MenuItem selected={abandoned} onClick={() => handleSelect('did_not_finish')}>
          {READING_STAGE_LABELS.did_not_finish}
        </MenuItem>
        {readingStage && [
          <Divider key="clear-divider" />,
          <MenuItem key="clear" onClick={() => handleSelect(null)}>
            {t('reflection.readingStageChip.clearStage')}
          </MenuItem>,
        ]}
      </Menu>
    </>
  );
};
