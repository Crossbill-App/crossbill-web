import { leavingProps } from '@/components/animations/leavingProps.ts';
import { CardList } from '@/components/CardList.tsx';
import { FlashcardSuggestionCard } from '@/pages/BookPage/Flashcards/FlashcardSuggestionCard.tsx';
import { Box, CircularProgress, Typography } from '@mui/material';
import { last } from 'lodash';
import {
  AnimatePresence,
  motion,
  MotionConfig,
  useIsPresent,
  type HTMLMotionProps,
} from 'motion/react';
import { useLayoutEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import type { ListedSuggestion } from './hooks/useAIFlashcardSuggestions.ts';

interface FadeOnExitProps extends HTMLMotionProps<'div'> {
  /** The element to render; `li` inside a list. */
  component?: 'div' | 'li';
}

/** Fades out when removed. */
const FadeOnExit = ({ component = 'div', ...props }: FadeOnExitProps) => {
  const isPresent = useIsPresent();
  const Element = motion[component] as typeof motion.div;

  return (
    <Element
      {...leavingProps(!isPresent)}
      initial={false}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.2, ease: 'easeInOut' }}
      {...props}
    />
  );
};

/** Focus on a suggestion that leaves goes to the same button of the next one, else of the one before. */
const passFocusOn = (container: HTMLElement) => {
  const focused = container.querySelector<HTMLElement>('li[inert] button:focus');
  const leaving = focused?.closest('li');
  if (!focused || !leaving) return;

  const staying = [...container.querySelectorAll('li:not([inert])')];
  const heir =
    staying.find(
      (item) => leaving.compareDocumentPosition(item) & Node.DOCUMENT_POSITION_FOLLOWING
    ) ?? last(staying);
  const position = [...leaving.querySelectorAll('button')].indexOf(focused as HTMLButtonElement);
  heir?.querySelectorAll('button')[position]?.focus({ preventScroll: true });
};

interface FlashcardSuggestionsProps {
  suggestions: ListedSuggestion[];
  isLoading: boolean;
  onAcceptSuggestion: (suggestion: ListedSuggestion) => void;
  onRejectSuggestion: (id: string) => void;
}

export const FlashcardSuggestions = ({
  suggestions,
  isLoading,
  onAcceptSuggestion,
  onRejectSuggestion,
}: FlashcardSuggestionsProps) => {
  const { t } = useTranslation();
  const container = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (container.current) passFocusOn(container.current);
  }, [suggestions]);

  if (isLoading) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', my: 2 }}>
        <CircularProgress size={24} />
      </Box>
    );
  }

  return (
    <MotionConfig reducedMotion="user">
      <Box ref={container} sx={{ position: 'relative' }}>
        <AnimatePresence mode="popLayout">
          {suggestions.length > 0 && (
            <FadeOnExit key="suggestions">
              <Typography variant="subtitle2" gutterBottom sx={{ color: 'text.secondary', pt: 2 }}>
                {t('flashcards.aiSuggestions.title')}
              </Typography>
              <CardList sx={{ position: 'relative' }}>
                <AnimatePresence mode="popLayout">
                  {suggestions.map((suggestion) => (
                    <FadeOnExit key={suggestion.id} component="li" layout="position">
                      <FlashcardSuggestionCard
                        question={suggestion.question}
                        answer={suggestion.answer}
                        onAccept={() => onAcceptSuggestion(suggestion)}
                        onReject={() => onRejectSuggestion(suggestion.id)}
                      />
                    </FadeOnExit>
                  ))}
                </AnimatePresence>
              </CardList>
            </FadeOnExit>
          )}
        </AnimatePresence>
      </Box>
    </MotionConfig>
  );
};
