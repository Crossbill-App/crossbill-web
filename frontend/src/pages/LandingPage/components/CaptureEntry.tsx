import type { RecentCapture } from '@/api/generated/model';
import { HoverableCardActionArea } from '@/components/cards/HoverableCardActionArea';
import { MetadataRow } from '@/components/cards/MetadataRow.tsx';
import { LabelIndicator } from '@/pages/BookPage/common/LabelIndicator.tsx';
import { NoteKindChip } from '@/pages/BookPage/Notes/NoteKindChip';
import { HighlightsIcon } from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes.ts';
import { markdownStyles } from '@/theme/theme';
import { clampToLines } from '@/utils/clampToLines.ts';
import { formatTime } from '@/utils/date.ts';
import { buildPreviewText } from '@/utils/highlightPreview.ts';
import { Box, Link, Typography, useTheme } from '@mui/material';
import { createLink } from '@tanstack/react-router';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';

import { captureLinkProps, moreInBookLinkProps } from './captureLinks.ts';

/** See `GlobalSearchResultRow`: MUI's own `component={Link}` drops the search params. */
const LinkCardActionArea = createLink(HoverableCardActionArea);
const RouterLink = createLink(Link);

const ENTRY_PADDING = 1.5;
const ENTRY_GAP = 1.5;
/** Leaves about 70 characters of body text per line. */
const ENTRY_MAX_WIDTH = '42rem';

interface CaptureEntryProps {
  capture: RecentCapture;
}

/**
 * One highlight or note in the dashboard's feed.
 *
 * A highlight is marked by the quote glyph, as on the book page; a note by
 * its title and kind chip.
 */
export const CaptureEntry = ({ capture }: CaptureEntryProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const isHighlight = capture.kind === 'highlight';
  // Long names drop below a chip, which would squeeze them, but wrap beside a Color's dot.
  const hasChip = Boolean(capture.label?.text || capture.note_kind);

  return (
    <Box sx={{ maxWidth: { lg: ENTRY_MAX_WIDTH } }}>
      <LinkCardActionArea
        {...captureLinkProps(capture)}
        sx={{
          display: 'flex',
          alignItems: 'flex-start',
          gap: ENTRY_GAP,
          textAlign: 'left',
          p: ENTRY_PADDING,
        }}
      >
        {isHighlight && (
          <HighlightsIcon
            sx={{
              fontSize: ICON_SIZE.prominent,
              color: 'primary.main',
              flexShrink: 0,
              mt: 0.3,
              opacity: 0.7,
            }}
          />
        )}

        {/* Baseline-aligned with the time, so the time reads level with the first line. */}
        <Box sx={{ flex: 1, minWidth: 0, alignSelf: 'baseline' }}>
          {/* An h4: the day this capture sits under is the h3 above it. */}
          {capture.title && (
            <Typography variant="h3" component="h4">
              {capture.title}
            </Typography>
          )}

          {capture.text &&
            (isHighlight ? (
              <Typography variant="body1">{buildPreviewText(capture.text)}</Typography>
            ) : (
              // Markdown, as `NoteCard` renders the same body.
              <Box sx={{ ...markdownStyles(theme), ...clampToLines(2) }}>
                <ReactMarkdown>{capture.text}</ReactMarkdown>
              </Box>
            ))}

          <Box sx={{ display: 'flex', gap: 1, mt: 0.5, flexWrap: hasChip ? 'wrap' : 'nowrap' }}>
            {/* One caption line high, so the dot or chip centers on the first line of the names. */}
            <Box
              sx={{
                typography: 'caption',
                height: '1lh',
                maxWidth: '100%',
                display: 'flex',
                alignItems: 'center',
                '&:empty': { display: 'none' },
              }}
            >
              <LabelIndicator label={capture.label} />
              <NoteKindChip kind={capture.note_kind} />
            </Box>
            <MetadataRow
              variant="caption"
              items={[capture.book_title, capture.chapter_name]}
              sx={{ overflowWrap: 'anywhere' }}
            />
          </Box>
        </Box>

        <Typography
          variant="caption"
          sx={{ color: 'text.secondary', whiteSpace: 'nowrap', alignSelf: 'baseline' }}
        >
          {formatTime(capture.captured_at)}
        </Typography>
      </LinkCardActionArea>

      {capture.more_in_book > 0 && (
        <RouterLink
          {...moreInBookLinkProps(capture)}
          sx={{
            display: 'inline-block',
            ml: isHighlight
              ? `calc(${theme.spacing(ENTRY_PADDING + ENTRY_GAP)} + ${ICON_SIZE.prominent}px)`
              : ENTRY_PADDING,
            mb: 1,
            color: 'text.secondary',
            fontSize: '0.8rem',
            borderRadius: 0.5,
            textDecoration: 'none',
            '&:hover': { textDecoration: 'underline' },
          }}
        >
          {t('landing.captureEntry.moreInBook', {
            count: capture.more_in_book,
            book: capture.book_title,
          })}
        </RouterLink>
      )}
    </Box>
  );
};
