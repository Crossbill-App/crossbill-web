import { starChapter, unstarChapter } from '@/api/generated/chapters/chapters.ts';
import { useGenerateChapterDigest } from '@/api/generated/digest/digest';
import { AIActionButton } from '@/components/buttons/AIActionButton.tsx';
import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { OpenInReaderButton } from '@/components/buttons/OpenInReaderButton.tsx';
import { StarButton } from '@/components/buttons/StarButton.tsx';
import { ConfirmationDialog } from '@/components/dialogs/ConfirmationDialog.tsx';
import { DialogToolbar } from '@/components/dialogs/DialogToolbar.tsx';
import { AIFeature } from '@/components/features/AIFeature.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { AIIcon, DiscussionIcon, LinkIcon, QuizIcon, RegenerateIcon } from '@/theme/Icons.tsx';
import { copyUrlWithSearchParam } from '@/utils/clipboard.ts';
import { CircularProgress } from '@mui/material';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

interface ChapterToolbarProps {
  chapterId: number;
  bookId: number;
  starred: boolean;
  hasDigest: boolean;
  onStartQuiz: () => void;
  onStartDiscussion: () => void;
}

export const ChapterToolbar = ({
  chapterId,
  bookId,
  starred,
  hasDigest,
  onStartQuiz,
  onStartDiscussion,
}: ChapterToolbarProps) => {
  const { t } = useTranslation();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();
  const [confirmationOpen, setConfirmationOpen] = useState(false);

  const { mutate: generate, isPending } = useGenerateChapterDigest({
    mutation: {
      onError: mutationErrorHandler(t('structure.chapterDetail.toolbar.generateDigestFailed'), {
        400: t('structure.chapterDetail.toolbar.chapterTooShort'),
      }),
      onSuccess: () => {
        cache.digestChanged(bookId);
      },
    },
  });

  const handleGenerate = () => {
    if (hasDigest) {
      setConfirmationOpen(true);
      return;
    }
    generate({ chapterId });
  };

  const handleConfirmRegenerate = () => {
    setConfirmationOpen(false);
    generate({ chapterId });
  };

  const title = hasDigest
    ? t('structure.chapterDetail.toolbar.regenerateDigest')
    : t('structure.chapterDetail.toolbar.generateDigest');
  const icon = hasDigest ? <RegenerateIcon /> : <AIIcon />;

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
        <StarButton
          bookId={bookId}
          starred={starred}
          onStar={() => starChapter(chapterId)}
          onUnstar={() => unstarChapter(chapterId)}
        />
        <AIFeature>
          <AIActionButton
            text={t('structure.chapterDetail.toolbar.quizMe')}
            onClick={onStartQuiz}
            iconOnly
            icon={<QuizIcon />}
          />
          <AIActionButton
            text={t('structure.chapterDetail.toolbar.discussChapter')}
            onClick={onStartDiscussion}
            iconOnly
            icon={<DiscussionIcon />}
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
