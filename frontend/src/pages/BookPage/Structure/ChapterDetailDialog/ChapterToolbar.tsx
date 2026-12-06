import { useGenerateChapterDigest } from '@/api/generated/digest/digest';
import { AIActionButton } from '@/components/buttons/AIActionButton.tsx';
import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { OpenInReaderButton } from '@/components/buttons/OpenInReaderButton.tsx';
import { ConfirmationDialog } from '@/components/dialogs/ConfirmationDialog.tsx';
import { DialogToolbar } from '@/components/dialogs/DialogToolbar.tsx';
import { AIFeature } from '@/components/features/AIFeature.tsx';
import { useSnackbar } from '@/context/SnackbarContext.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { AIIcon, ChatIcon, LinkIcon, QuizIcon, RegenerateIcon } from '@/theme/Icons.tsx';
import { copyUrlWithSearchParam } from '@/utils/clipboard.ts';
import { CircularProgress } from '@mui/material';
import type { AxiosError } from 'axios';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

interface ChapterToolbarProps {
  chapterId: number;
  bookId: number;
  hasSummary: boolean;
  onStartQuiz: () => void;
  onStartChat: () => void;
}

export const ChapterToolbar = ({
  chapterId,
  bookId,
  hasSummary,
  onStartQuiz,
  onStartChat,
}: ChapterToolbarProps) => {
  const { t } = useTranslation();
  const cache = useCacheEvents();
  const { showSnackbar } = useSnackbar();
  const mutationErrorHandler = useMutationErrorHandler();
  const [confirmationOpen, setConfirmationOpen] = useState(false);

  const { mutate: generate, isPending } = useGenerateChapterDigest<AxiosError>({
    mutation: {
      onError: (error) => {
        // The only refusal this endpoint answers with 400.
        if (error.response?.status === 400)
          showSnackbar(t('structure.chapterDetail.toolbar.chapterTooShort'), 'error');
        else
          mutationErrorHandler(t('structure.chapterDetail.toolbar.generateSummaryFailed'))(error);
      },
      onSuccess: () => {
        cache.digestChanged(bookId);
      },
    },
  });

  const handleGenerate = () => {
    if (hasSummary) {
      setConfirmationOpen(true);
      return;
    }
    generate({ chapterId });
  };

  const handleConfirmRegenerate = () => {
    setConfirmationOpen(false);
    generate({ chapterId });
  };

  const title = hasSummary
    ? t('structure.chapterDetail.toolbar.regenerateSummary')
    : t('structure.chapterDetail.toolbar.generateSummary');
  const icon = hasSummary ? <RegenerateIcon /> : <AIIcon />;

  // A link that works from any context: `chapterId` is only a validated search
  // param on the structure route, so build the URL on that route.
  const handleCopyLink = async () => {
    await copyUrlWithSearchParam(
      'chapterId',
      chapterId,
      `${window.location.origin}/book/${bookId}/structure`
    );
  };

  // The toolbar itself is not an AI feature — only the AI buttons are, and
  // gating the whole row would take copy-link away with it.
  return (
    <>
      <DialogToolbar>
        <OpenInReaderButton bookId={bookId} chapterId={chapterId} />
        <IconButtonWithTooltip
          label={t('structure.chapterDetail.toolbar.copyLink')}
          onClick={() => void handleCopyLink()}
          icon={<LinkIcon />}
        />
        <AIFeature>
          <AIActionButton
            text={t('structure.chapterDetail.toolbar.quizMe')}
            onClick={onStartQuiz}
            iconOnly
            icon={<QuizIcon />}
          />
          <AIActionButton
            text={t('structure.chapterDetail.toolbar.chatAboutChapter')}
            onClick={onStartChat}
            iconOnly
            icon={<ChatIcon />}
          />
          {isPending ? (
            <CircularProgress size={24} sx={{ m: '4px' }} />
          ) : (
            <AIActionButton text={title} onClick={handleGenerate} iconOnly icon={icon} />
          )}
        </AIFeature>
      </DialogToolbar>

      <ConfirmationDialog
        open={confirmationOpen}
        onClose={() => setConfirmationOpen(false)}
        onConfirm={handleConfirmRegenerate}
        confirmText={t('structure.chapterDetail.toolbar.regenerateConfirm.confirm')}
        confirmColor="error"
        message={t('structure.chapterDetail.toolbar.regenerateConfirm.message')}
      />
    </>
  );
};
