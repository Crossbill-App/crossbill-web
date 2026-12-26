import { StarredIcon } from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes.ts';
import { useTranslation } from 'react-i18next';

interface StarredMarkProps {
  size?: keyof typeof ICON_SIZE;
}

/** Shows that a highlight or a chapter is starred. */
export const StarredMark = ({ size = 'ui' }: StarredMarkProps) => {
  const { t } = useTranslation();

  return (
    <StarredIcon
      titleAccess={t('common.labels.starred')}
      sx={{
        fontSize: ICON_SIZE[size],
        color: 'text.secondary',
        verticalAlign: 'text-bottom',
      }}
    />
  );
};
