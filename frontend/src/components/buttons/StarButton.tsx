import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { StarIcon, StarredIcon } from '@/theme/Icons.tsx';
import { useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { IconButtonWithTooltip } from './IconButtonWithTooltip.tsx';

interface StarButtonProps {
  bookId: number;
  starred: boolean;
  onStar: () => Promise<unknown>;
  onUnstar: () => Promise<unknown>;
  disabled?: boolean;
}

/** Stars or unstars the highlight or chapter its dialog shows. */
export const StarButton = ({ bookId, starred, onStar, onUnstar, disabled }: StarButtonProps) => {
  const { t } = useTranslation();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();

  const { mutate: toggle, isPending } = useMutation({
    mutationFn: starred ? onUnstar : onStar,
    onSuccess: () => cache.starChanged(bookId),
    onError: mutationErrorHandler(t('common.errors.saveStar')),
  });

  return (
    <IconButtonWithTooltip
      label={starred ? t('common.actions.unstar') : t('common.actions.star')}
      onClick={() => toggle()}
      disabled={disabled || isPending}
      icon={
        starred ? <StarredIcon sx={{ color: (theme) => theme.customColors.star }} /> : <StarIcon />
      }
    />
  );
};
