import { Rating } from '@mui/material';
import { useTranslation } from 'react-i18next';

export const RATING_STEP = 0.5;

interface BookRatingProps {
  rating: number;
}

/** The user's Book Rating as a row of small stars, to be read and not changed. */
export const BookRating = ({ rating }: BookRatingProps) => {
  const { t } = useTranslation();

  return (
    <Rating
      readOnly
      size="small"
      value={rating}
      precision={RATING_STEP}
      getLabelText={(count) => t('components.bookRating.stars', { count })}
    />
  );
};
