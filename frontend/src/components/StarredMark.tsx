import { StarredIcon } from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes.ts';
import { useTranslation } from 'react-i18next';

/** Shows that a highlight or a chapter is starred. */
export const StarredMark = () => {
  const { t } = useTranslation();

  return (
    <StarredIcon
      titleAccess={t('common.labels.starred')}
      sx={{
        fontSize: ICON_SIZE.ui,
        color: (theme) => theme.customColors.star,
        flexShrink: 0,
        verticalAlign: 'text-bottom',
      }}
    />
  );
};
