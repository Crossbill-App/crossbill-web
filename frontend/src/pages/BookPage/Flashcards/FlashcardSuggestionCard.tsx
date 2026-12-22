import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip';
import { FlashcardCard } from '@/pages/BookPage/Flashcards/FlashcardCard.tsx';
import { AcceptIcon, EditIcon, RejectIcon, SavedIcon } from '@/theme/Icons.tsx';
import { Chip } from '@mui/material';
import { useTranslation } from 'react-i18next';

export type FlashcardSuggestionState = 'unsaved' | 'saving' | 'saved';

export interface FlashcardSuggestionCardProps {
  question: string;
  answer: string;
  sourceHighlightText?: string;
  state?: FlashcardSuggestionState;
  onAccept: () => void;
  onEdit: () => void;
  onReject: () => void;
}

export const FlashcardSuggestionCard = ({
  question,
  answer,
  sourceHighlightText,
  state = 'unsaved',
  onAccept,
  onEdit,
  onReject,
}: FlashcardSuggestionCardProps) => {
  const { t } = useTranslation();
  const handleAccept = (e: React.MouseEvent) => {
    e.stopPropagation();
    onAccept();
  };

  const handleReject = (e: React.MouseEvent) => {
    e.stopPropagation();
    onReject();
  };

  const isSaved = state === 'saved';
  const isSaving = state === 'saving';

  return (
    <FlashcardCard
      question={question}
      answer={answer}
      sourceHighlightText={sourceHighlightText}
      badge={
        isSaved && (
          <Chip
            size="small"
            variant="outlined"
            color="success"
            icon={<SavedIcon />}
            label={t('common.status.saved')}
          />
        )
      }
      renderActions={() =>
        !isSaved && (
          <>
            <IconButtonWithTooltip
              label={t('flashcards.aiSuggestions.accept')}
              onClick={handleAccept}
              disabled={isSaving}
              icon={<AcceptIcon fontSize="small" />}
            />
            <IconButtonWithTooltip
              label={t('flashcards.aiSuggestions.edit')}
              onClick={onEdit}
              disabled={isSaving}
              icon={<EditIcon fontSize="small" />}
            />
            <IconButtonWithTooltip
              label={t('flashcards.aiSuggestions.reject')}
              onClick={handleReject}
              disabled={isSaving}
              icon={<RejectIcon fontSize="small" />}
            />
          </>
        )
      }
    />
  );
};
