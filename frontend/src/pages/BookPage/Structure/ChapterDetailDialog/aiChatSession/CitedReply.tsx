import { Collapsable } from '@/components/animations/Collapsable.tsx';
import { CollapseChevron } from '@/components/CollapseChevron.tsx';
import { BottomDrawer } from '@/components/layout/BottomDrawer.tsx';
import { markdownStyles } from '@/theme/theme';
import {
  Box,
  Button,
  ButtonBase,
  Popover,
  Typography,
  useMediaQuery,
  useTheme,
} from '@mui/material';
import { type ComponentProps, createContext, memo, useContext, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';

import { type CitedSource, citedNumber, sourceTitle, withNumberedCitations } from './citations.ts';
import { SourceKindLabel, SourcePreview } from './SourcePreview.tsx';

const POPOVER_LINES = 8;

interface ShownSource {
  number: number;
  anchor: HTMLElement;
}

interface CitationState {
  shownNumber: number | null;
  show: (shown: ShownSource) => void;
}

const CitationContext = createContext<CitationState>({ shownNumber: null, show: () => {} });

const CitationNumber = ({ number }: { number: number }) => {
  const { t } = useTranslation();
  const { shownNumber, show } = useContext(CitationContext);
  const isShown = shownNumber === number;

  return (
    <ButtonBase
      aria-label={t('structure.chapterDetail.aiChatSession.sources.source', { number })}
      aria-haspopup="dialog"
      aria-expanded={isShown}
      onClick={(event) => show({ number, anchor: event.currentTarget })}
      sx={{
        position: 'relative',
        verticalAlign: 'text-top',
        minWidth: 18,
        height: 18,
        px: 0.5,
        mx: 0.25,
        borderRadius: 0.5,
        typography: 'body2',
        fontSize: '0.7rem',
        fontWeight: 600,
        lineHeight: 1,
        color: isShown ? 'primary.contrastText' : 'primary.main',
        bgcolor: isShown ? 'primary.main' : 'action.selected',
        // A finger-sized target around a small number.
        '&::after': { content: '""', position: 'absolute', inset: '-10px -4px' },
      }}
    >
      {number}
    </ButtonBase>
  );
};

const LinkOrCitation = ({ href, children }: ComponentProps<'a'>) => {
  const number = citedNumber(href);
  return number === null ? <a href={href}>{children}</a> : <CitationNumber number={number} />;
};

// One identity for every render: a new one would remount the numbers and lose the popover's anchor.
const MARKDOWN_COMPONENTS = { a: LinkOrCitation };

interface CitedReplyProps {
  text: string;
  sources: CitedSource[];
  /** The Book the AI Chat Session is about. */
  bookId: number;
}

/** A reply's text, whose citations open their sources, and the folded list of those sources. */
export const CitedReply = memo(({ text, sources, bookId }: CitedReplyProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const isPhone = useMediaQuery(theme.breakpoints.down('sm'));
  // Kept while the popover closes, so that it does not empty before it is gone.
  const [shown, setShown] = useState<ShownSource | null>(null);
  const [isOpen, setIsOpen] = useState(false);

  const show = (next: ShownSource) => {
    setShown(next);
    setIsOpen(true);
  };
  const close = () => setIsOpen(false);
  const source = shown && sources[shown.number - 1];
  const dialogProps = {
    role: 'dialog',
    'aria-label':
      shown === null
        ? undefined
        : t('structure.chapterDetail.aiChatSession.sources.source', { number: shown.number }),
  };

  return (
    <CitationContext value={{ shownNumber: isOpen && shown ? shown.number : null, show }}>
      <Box sx={markdownStyles(theme)}>
        <ReactMarkdown components={MARKDOWN_COMPONENTS}>
          {withNumberedCitations(text, sources)}
        </ReactMarkdown>
      </Box>
      {sources.length > 0 && <SourceList sources={sources} onShow={show} />}
      {isPhone ? (
        <BottomDrawer open={isOpen} onClose={close} paperProps={dialogProps}>
          {source && <SourcePreview source={source} bookId={bookId} />}
        </BottomDrawer>
      ) : (
        <Popover
          open={isOpen}
          anchorEl={shown?.anchor}
          onClose={close}
          anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
          slotProps={{ paper: { ...dialogProps, sx: { width: 400, p: 2, mt: 0.5 } } }}
        >
          {source && <SourcePreview source={source} bookId={bookId} lines={POPOVER_LINES} />}
        </Popover>
      )}
    </CitationContext>
  );
});
CitedReply.displayName = 'CitedReply';

interface SourceListProps {
  sources: CitedSource[];
  onShow: (shown: ShownSource) => void;
}

const SourceList = ({ sources, onShow }: SourceListProps) => {
  const { t } = useTranslation();
  const [isExpanded, setIsExpanded] = useState(false);
  const listId = useId();

  return (
    <Box sx={{ mt: 1 }}>
      <Button
        size="small"
        aria-expanded={isExpanded}
        aria-controls={isExpanded ? listId : undefined}
        onClick={() => setIsExpanded(!isExpanded)}
        endIcon={<CollapseChevron isExpanded={isExpanded} />}
      >
        {t('structure.chapterDetail.aiChatSession.sources.count', { count: sources.length })}
      </Button>
      <Collapsable isExpanded={isExpanded}>
        <Box component="ol" id={listId} sx={{ listStyle: 'none', m: 0, p: 0 }}>
          {sources.map((source, index) => (
            <li key={source.id}>
              <ButtonBase
                aria-haspopup="dialog"
                onClick={(event) => onShow({ number: index + 1, anchor: event.currentTarget })}
                sx={{
                  width: '100%',
                  justifyContent: 'flex-start',
                  textAlign: 'left',
                  gap: 1,
                  px: 1,
                  py: 0.75,
                  borderRadius: 0.5,
                }}
              >
                <Typography variant="body2" component="span" sx={{ fontWeight: 600, minWidth: 14 }}>
                  {index + 1}
                </Typography>
                <SourceKindLabel kind={source.kind} />
                <Typography variant="body2" component="span" noWrap>
                  {sourceTitle(source) ?? source.text}
                </Typography>
              </ButtonBase>
            </li>
          ))}
        </Box>
      </Collapsable>
    </Box>
  );
};
