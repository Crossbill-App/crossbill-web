import type { FlashcardReviewRequestRating } from '@/api/generated/model';
import { isTextEntry } from '@/utils/isTextEntry.ts';
import { useEffect, useEffectEvent } from 'react';

export const RATINGS: readonly { key: string; rating: FlashcardReviewRequestRating }[] = [
  { key: '1', rating: 'again' },
  { key: '2', rating: 'hard' },
  { key: '3', rating: 'good' },
  { key: '4', rating: 'easy' },
];

interface ReviewKeyHandlers {
  enabled: boolean;
  revealed: boolean;
  onReveal: () => void;
  onRate: (rating: FlashcardReviewRequestRating) => void;
}

const isControl = (target: EventTarget | null) =>
  target instanceof HTMLElement && target.closest('button, a, [role="button"]') !== null;

/** Space or Enter shows the answer, and 1 to 4 rate it. A focused control keeps Space and Enter for itself. */
export const useReviewKeys = ({ enabled, revealed, onReveal, onRate }: ReviewKeyHandlers) => {
  const onKeyDown = useEffectEvent((event: KeyboardEvent) => {
    if (!enabled || event.defaultPrevented || event.repeat) return;
    if (event.altKey || event.ctrlKey || event.metaKey || isTextEntry(event.target)) return;

    if (!revealed && (event.key === ' ' || event.key === 'Enter')) {
      if (isControl(event.target)) return;
      event.preventDefault();
      onReveal();
      return;
    }

    const pressed = RATINGS.find(({ key }) => key === event.key);
    if (revealed && pressed) {
      event.preventDefault();
      onRate(pressed.rating);
    }
  });

  useEffect(() => {
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);
};
