import type { Highlight } from '@/api/generated/model';
import { HoverableCardActionArea } from '@/components/cards/HoverableCardActionArea';
import { MetadataRow } from '@/components/cards/MetadataRow.tsx';
import { CountWithIcon } from '@/components/CountWithIcon.tsx';
import { StarredMark } from '@/components/StarredMark.tsx';
import { TagChipList } from '@/components/TagChipList.tsx';
import { LabelIndicator } from '@/pages/BookPage/common/LabelIndicator.tsx';
import { WithheldChip } from '@/pages/BookPage/common/WithheldChip.tsx';
import { DateIcon, FlashcardsIcon, HighlightsIcon, NotesIcon } from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes.ts';
import { formatDate } from '@/utils/date.ts';
import { buildPreviewText } from '@/utils/highlightPreview.ts';
import { Box, Typography } from '@mui/material';
import { memo, useMemo } from 'react';

export interface HighlightCardProps {
  highlight: Highlight;
  /** Notes linked to this highlight. Not on the payload — see `useNoteCountsByHighlight`. */
  noteCount?: number;
  onOpenModal?: (highlightId: number) => void;
}

interface FooterProps {
  highlight: Highlight;
  noteCount: number;
}

const Footer = ({ highlight, noteCount }: FooterProps) => {
  return (
    <Box
      sx={{
        display: 'flex',
        flexDirection: { xs: 'column', sm: 'row' },
        gap: 2,
        mt: 1,
      }}
    >
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          gap: 1,
          pl: 4.5,
        }}
      >
        <LabelIndicator label={highlight.label} size="small" />
        <WithheldChip withheld={highlight.withheld} />
        <DateIcon sx={{ fontSize: ICON_SIZE.inline, color: 'text.secondary' }} />
        <MetadataRow
          variant="caption"
          items={[
            formatDate(highlight.datetime),
            !!noteCount && <CountWithIcon icon={NotesIcon} count={noteCount} unit="notes" />,
            !!highlight.flashcards.length && (
              <CountWithIcon
                icon={FlashcardsIcon}
                count={highlight.flashcards.length}
                unit="flashcards"
              />
            ),
          ]}
        />
      </Box>

      <Box>
        <TagChipList tags={highlight.tags} />
      </Box>
    </Box>
  );
};

/**
 * One highlight in a list, opening the highlight dialog when clicked.
 */
export const HighlightCard = memo(function HighlightCard({
  highlight,
  noteCount = 0,
  onOpenModal,
}: HighlightCardProps) {
  const previewText = useMemo(() => buildPreviewText(highlight.text), [highlight.text]);

  const handleOpenModal = () => {
    onOpenModal?.(highlight.id);
  };

  return (
    <HoverableCardActionArea
      id={`highlight-${highlight.id}`}
      onClick={handleOpenModal}
      sx={{
        py: 1,
        pl: 2.5,
      }}
    >
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Box sx={{ display: 'flex', alignItems: 'start', gap: 1.5 }}>
          <HighlightsIcon
            sx={{
              fontSize: ICON_SIZE.prominent,
              color: 'primary.main',
              flexShrink: 0,
              mt: 0.3,
              opacity: 0.7,
            }}
          />
          <Typography
            variant="body1"
            sx={{
              color: 'text.primary',
              flex: 1,
              minWidth: 0,
            }}
          >
            {previewText}
          </Typography>
          {highlight.starred && <StarredMark />}
        </Box>

        <Footer highlight={highlight} noteCount={noteCount} />
      </Box>
    </HoverableCardActionArea>
  );
});
