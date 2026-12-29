import { RetryAlert } from '@/components/RetryAlert.tsx';
import { useTranslation } from 'react-i18next';
import { DashboardSection } from './DashboardSection.tsx';

interface DueForReviewErrorProps {
  onRetry: () => void;
  retrying: boolean;
}

/** Stands where the due flashcards would, so that a failed load does not pass for nothing due. */
export const DueForReviewError = ({ onRetry, retrying }: DueForReviewErrorProps) => {
  const { t } = useTranslation();

  return (
    <DashboardSection title={t('landing.waitingForYou.title')}>
      <RetryAlert onRetry={onRetry} retrying={retrying}>
        {t('landing.dueForReview.loadError')}
      </RetryAlert>
    </DashboardSection>
  );
};
