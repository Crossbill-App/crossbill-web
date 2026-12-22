import { BookCover } from '@/components/BookCover.tsx';
import { HoverableCardActionArea } from '@/components/cards/HoverableCardActionArea';
import {
  rowLinkProps,
  SEARCH_ROW_TYPE_LABEL_KEYS,
  type GlobalSearchRow,
} from '@/components/search/globalSearchRows.ts';
import { clampToLines } from '@/utils/clampToLines.ts';
import { Box, Chip, Stack, Typography } from '@mui/material';
import { createLink } from '@tanstack/react-router';
import { useTranslation } from 'react-i18next';

const LinkCardActionArea = createLink(HoverableCardActionArea);

const CARD_WIDTH = { xs: 232, sm: 268 };

interface RelatedContentCardProps {
  row: GlobalSearchRow;
}

/**
 * One semantic match, sized for a carousel rather than a dropdown.
 *
 * Same information as `GlobalSearchResultRow` and reached through the same
 * `rowLinkProps`, but laid out vertically: a strip of these sits under content
 * the reader is already reading, where a few lines of the match are worth more
 * than the two a dropdown row can afford.
 */
export const RelatedContentCard = ({ row }: RelatedContentCardProps) => {
  const { t } = useTranslation();

  return (
    <LinkCardActionArea
      {...rowLinkProps(row)}
      sx={{
        display: 'flex',
        alignItems: 'stretch',
        width: CARD_WIDTH,
        height: '100%',
        p: 2,
        bgcolor: 'background.paper',
        boxShadow: 1,
      }}
    >
      {/* Flex gap, because the margins `spacing` sets would override the footer's `auto`. */}
      <Stack spacing={1} useFlexGap sx={{ width: '100%', minWidth: 0 }}>
        <Box>
          <Chip label={t(SEARCH_ROW_TYPE_LABEL_KEYS[row.type])} variant="outlined" />
        </Box>

        {row.title && (
          <Typography variant="subtitle2" noWrap>
            {row.title}
          </Typography>
        )}

        <Typography variant="body2" sx={clampToLines(5)}>
          {row.text}
        </Typography>

        <Box sx={{ mt: 'auto', pt: 1, display: 'flex', alignItems: 'center', gap: 1 }}>
          <BookCover
            coverFile={row.coverFile}
            blurhash={row.coverBlurhash}
            title={row.bookTitle}
            width={28}
            height={40}
            sx={{ borderRadius: 0.5, flexShrink: 0 }}
          />
          <Typography variant="caption" color="text.secondary" sx={clampToLines(2)}>
            {row.chapterLabel ? `${row.bookTitle} · ${row.chapterLabel}` : row.bookTitle}
          </Typography>
        </Box>
      </Stack>
    </LinkCardActionArea>
  );
};
