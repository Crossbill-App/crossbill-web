import { starHighlight, unstarHighlight } from '@/api/generated/highlights/highlights.ts';
import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { OpenInReaderButton } from '@/components/buttons/OpenInReaderButton.tsx';
import { StarButton } from '@/components/buttons/StarButton.tsx';
import { DialogToolbar } from '@/components/dialogs/DialogToolbar.tsx';
import { CopyIcon, DeleteIcon, LinkIcon } from '@/theme/Icons.tsx';
import { copyUrlWithSearchParam } from '@/utils/clipboard.ts';
import { useTranslation } from 'react-i18next';

interface ToolbarProps {
  highlightId: number;
  bookId: number;
  highlightText: string;
  starred: boolean;
  onDelete: () => void;
  disabled?: boolean;
}

export const Toolbar = ({
  highlightId,
  bookId,
  highlightText,
  starred,
  onDelete,
  disabled = false,
}: ToolbarProps) => {
  const { t } = useTranslation();

  // Copy a link that works from any context: `highlightId` is only a validated
  // search param on the highlights route, so build the URL on that route —
  // copying the current URL from e.g. the chapter dialog would be a dead link.
  const handleCopyLink = async () => {
    await copyUrlWithSearchParam(
      'highlightId',
      highlightId,
      `${window.location.origin}/book/${bookId}/highlights`
    );
  };

  const handleCopyContent = async () => {
    await navigator.clipboard.writeText(highlightText);
  };

  return (
    <DialogToolbar>
      <OpenInReaderButton bookId={bookId} highlightId={highlightId} />
      <IconButtonWithTooltip
        label={t('highlights.toolbar.copyLink')}
        onClick={handleCopyLink}
        disabled={disabled}
        icon={<LinkIcon />}
      />
      <IconButtonWithTooltip
        label={t('highlights.toolbar.copyContent')}
        onClick={handleCopyContent}
        disabled={disabled}
        icon={<CopyIcon />}
      />
      <StarButton
        bookId={bookId}
        starred={starred}
        onStar={() => starHighlight(bookId, highlightId)}
        onUnstar={() => unstarHighlight(bookId, highlightId)}
        disabled={disabled}
      />
      <IconButtonWithTooltip
        label={t('highlights.toolbar.deleteHighlight')}
        onClick={onDelete}
        disabled={disabled}
        icon={<DeleteIcon />}
      />
    </DialogToolbar>
  );
};
