import { Eyebrow } from '@/components/typography/Eyebrow.tsx';
import {
  AIIcon,
  BookCoverIcon,
  ExternalLinkIcon,
  HighlightsIcon,
  NotesIcon,
  ReaderIcon,
} from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes.ts';
import { markdownStyles } from '@/theme/theme';
import { clampToLines } from '@/utils/clampToLines.ts';
import { Box, Button, Chip, Stack, Typography, useTheme } from '@mui/material';
import { createLink } from '@tanstack/react-router';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';

import { type CitedSource, sourceLinkProps, sourceTitle } from './citations.ts';

const LinkButton = createLink(Button);

const KINDS = {
  highlight: { Icon: HighlightsIcon, label: 'common.entities.highlight', isMarkdown: false },
  note: { Icon: NotesIcon, label: 'common.entities.note', isMarkdown: true },
  digest: {
    Icon: AIIcon,
    label: 'structure.chapterDetail.aiChatSession.sources.digest',
    isMarkdown: true,
  },
  book_text: {
    Icon: ReaderIcon,
    label: 'structure.chapterDetail.aiChatSession.sources.bookText',
    isMarkdown: false,
  },
} as const satisfies Record<
  CitedSource['kind'],
  { Icon: unknown; label: string; isMarkdown: boolean }
>;

export const SourceKindLabel = ({ kind }: { kind: CitedSource['kind'] }) => {
  const { t } = useTranslation();
  const { Icon, label } = KINDS[kind];
  return (
    <Stack
      direction="row"
      component="span"
      sx={{ alignItems: 'center', gap: 0.75, flexShrink: 0, color: 'text.secondary' }}
    >
      <Icon sx={{ fontSize: ICON_SIZE.inline }} />
      <Eyebrow component="span">{t(label)}</Eyebrow>
    </Stack>
  );
};

interface SourcePreviewProps {
  source: CitedSource;
  /** The Book the AI Chat Session is about. */
  bookId: number;
  /** Cuts the text at this many lines. */
  lines?: number;
}

export const SourcePreview = ({ source, bookId, lines }: SourcePreviewProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const title = sourceTitle(source);
  const linkProps = sourceLinkProps(source);

  return (
    <Stack sx={{ gap: 1, alignItems: 'flex-start' }}>
      <SourceKindLabel kind={source.kind} />
      {source.book && source.book.id !== bookId && (
        <Chip
          variant="outlined"
          icon={<BookCoverIcon />}
          label={t('structure.chapterDetail.aiChatSession.sources.otherBook', {
            title: source.book.title,
          })}
          sx={{ maxWidth: '100%' }}
        />
      )}
      {title && (
        <Typography variant="subtitle2" component="p">
          {title}
        </Typography>
      )}
      <Box sx={{ width: '100%', overflowWrap: 'anywhere', ...(lines && clampToLines(lines)) }}>
        {KINDS[source.kind].isMarkdown ? (
          <Box sx={markdownStyles(theme)}>
            <ReactMarkdown>{source.text}</ReactMarkdown>
          </Box>
        ) : (
          <Typography sx={{ whiteSpace: 'pre-line' }}>{source.text}</Typography>
        )}
      </Box>
      {source.kind === 'book_text' && source.overlaps_highlight && (
        <Typography variant="body2" sx={{ color: 'text.secondary' }}>
          {t('structure.chapterDetail.aiChatSession.sources.overlapsHighlight')}
        </Typography>
      )}
      {linkProps && (
        <LinkButton {...linkProps} target="_blank" size="small" endIcon={<ExternalLinkIcon />}>
          {t(`structure.chapterDetail.aiChatSession.sources.open.${source.kind}`)}
        </LinkButton>
      )}
    </Stack>
  );
};
