import { Button } from '@mui/material';
import { useTranslation } from 'react-i18next';

interface ShowMoreButtonProps {
  expanded: boolean;
  onToggle: () => void;
}

export const ShowMoreButton = ({ expanded, onToggle }: ShowMoreButtonProps) => {
  const { t } = useTranslation();

  return (
    <Button variant="text" size="small" sx={{ px: 0 }} onClick={onToggle} aria-expanded={expanded}>
      {expanded ? t('common.actions.showLess') : t('common.actions.showMore')}
    </Button>
  );
};
