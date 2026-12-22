import { Button, type ButtonProps } from '@mui/material';
import { useTranslation } from 'react-i18next';

interface ShowMoreButtonProps {
  expanded: boolean;
  onToggle: () => void;
  color?: ButtonProps['color'];
}

export const ShowMoreButton = ({ expanded, onToggle, color }: ShowMoreButtonProps) => {
  const { t } = useTranslation();

  return (
    <Button
      variant="text"
      size="small"
      color={color}
      sx={{ px: 0 }}
      onClick={onToggle}
      aria-expanded={expanded}
    >
      {expanded ? t('common.actions.showLess') : t('common.actions.showMore')}
    </Button>
  );
};
