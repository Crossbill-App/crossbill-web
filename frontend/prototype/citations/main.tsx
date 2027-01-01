/* eslint-disable */
// PROTOTYPE - throwaway. Three ways a cited reply can look and open its sources,
// switchable with ?variant=A|B|C and ?wait=spinner|text|steps.
// Run from frontend/: npx vite --config prototype/citations/vite.config.ts
// Then open http://localhost:5199/prototype/citations/index.html
import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { CommonDialogTitle } from '@/components/dialogs/CommonDialogTitle.tsx';
import { BottomDrawer } from '@/components/layout/BottomDrawer.tsx';
import '@/i18n';
import { AIChatMessageInput } from '@/pages/BookPage/Structure/ChapterDetailDialog/aiChatSession/AIChatMessageInput.tsx';
import {
  AIIcon,
  ArrowBackIcon,
  ArrowForwardIcon,
  BookCoverIcon,
  CloseIcon,
  ExpandMoreIcon,
  ExternalLinkIcon,
  HighlightsIcon,
  NotesIcon,
  ReaderIcon,
  SelectedIcon,
} from '@/theme/Icons.tsx';
import { markdownStyles, theme } from '@/theme/theme.ts';
import { clampToLines } from '@/utils/clampToLines.ts';
import {
  Box,
  Button,
  ButtonBase,
  Chip,
  CircularProgress,
  Collapse,
  CssBaseline,
  IconButton,
  Popover,
  Stack,
  ThemeProvider,
  Typography,
  useMediaQuery,
} from '@mui/material';
import { createContext, type ReactNode, useContext, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import ReactMarkdown from 'react-markdown';
import { CHAPTER, REPLIES, type Reply, type Source, type SourceKind, SOURCES } from './data.ts';

const KIND: Record<SourceKind, { label: string; Icon: typeof AIIcon; open: string }> = {
  text: { label: 'Book text', Icon: BookCoverIcon, open: 'Open in the reader' },
  highlight: { label: 'Your highlight', Icon: HighlightsIcon, open: 'Open highlight' },
  note: { label: 'Your note', Icon: NotesIcon, open: 'Open note' },
  digest: { label: 'AI summary', Icon: AIIcon, open: 'Open chapter' },
};

const VARIANTS = { A: 'Number + popover', B: 'Source cards', C: 'Named chip + panel' } as const;
type Variant = keyof typeof VARIANTS;
const WAITS = { spinner: 'Spinner', text: 'Timed text', steps: 'Live steps' } as const;
type Wait = keyof typeof WAITS;

const citedIn = (text: string) => [
  ...new Set([...text.matchAll(/\[(s\d+)\]/g)].map((match) => match[1])),
];
const place = (s: Source) => (s.isCurrentBook ? s.chapter : `${s.book} · ${s.chapter}`);
const destination = (s: Source) => `?dest=${s.id}`;

const MarkContext = createContext<(id: string) => ReactNode>(() => null);

// Stable identity: a new component each render would remount the marks and lose the popover's anchor.
const MARKDOWN_COMPONENTS = {
  a: ({ href, children }: { href?: string; children?: ReactNode }) => {
    const mark = useContext(MarkContext);
    return href?.startsWith('#s') ? <>{mark(href.slice(1))}</> : <a href={href}>{children}</a>;
  },
};

/** Renders a reply's markdown, handing each [sN] marker to `mark`. */
const ReplyText = ({ text, mark }: { text: string; mark: (id: string) => ReactNode }) => (
  <Box sx={markdownStyles(theme)}>
    <MarkContext value={mark}>
      <ReactMarkdown components={MARKDOWN_COMPONENTS}>
        {text.replace(/ ?\[(s\d+)\]/g, '\u2009[$1](#$1)')}
      </ReactMarkdown>
    </MarkContext>
  </Box>
);

const Bubble = ({ children, wide }: { children: ReactNode; wide?: boolean }) => (
  <Box
    sx={{
      alignSelf: 'flex-start',
      maxWidth: wide ? '100%' : { xs: '92%', sm: '80%' },
      minWidth: 0,
      p: 1.5,
      borderRadius: 2,
      bgcolor: theme.customColors.backgrounds.subtle,
    }}
  >
    {children}
  </Box>
);

const NumberMark = ({
  n,
  active,
  onClick,
}: {
  n: number;
  active?: boolean;
  onClick: (el: HTMLElement) => void;
}) => (
  <ButtonBase
    aria-label={`Source ${n}`}
    onClick={(e) => onClick(e.currentTarget)}
    sx={{
      position: 'relative',
      verticalAlign: 'text-top',
      minWidth: 18,
      height: 18,
      px: 0.5,
      mx: '2px',
      borderRadius: 1,
      fontSize: '0.7rem',
      fontWeight: 600,
      fontFamily: 'inherit',
      color: active ? 'primary.contrastText' : 'primary.main',
      bgcolor: active ? 'primary.main' : 'action.selected',
      // A finger-sized target around a small mark.
      '&::after': { content: '""', position: 'absolute', inset: '-10px -4px' },
    }}
  >
    {n}
  </ButtonBase>
);

const KindLine = ({ source }: { source: Source }) => {
  const { Icon, label } = KIND[source.kind];
  return (
    <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center', color: 'text.secondary' }}>
      <Icon sx={{ fontSize: 16 }} />
      <Typography variant="eyebrow">{label}</Typography>
      {source.isHighlighted && (
        <Typography variant="body2" color="text.secondary">
          · you highlighted part of this
        </Typography>
      )}
    </Stack>
  );
};

const OtherBook = ({ source }: { source: Source }) =>
  source.isCurrentBook ? null : (
    <Chip variant="outlined" icon={<BookCoverIcon />} label={`Other book: ${source.book}`} />
  );

const OpenButton = ({ source }: { source: Source }) => (
  <Button
    href={destination(source)}
    target="_blank"
    size="small"
    startIcon={source.kind === 'text' ? <ReaderIcon /> : undefined}
    endIcon={<ExternalLinkIcon />}
    sx={{ alignSelf: 'flex-start' }}
  >
    {KIND[source.kind].open}
  </Button>
);

const SourcePreview = ({ source, lines }: { source: Source; lines?: number }) => (
  <Stack spacing={1}>
    <KindLine source={source} />
    <Box>
      <OtherBook source={source} />
    </Box>
    <Typography variant="body2" color="text.secondary">
      {source.chapter}
    </Typography>
    {source.title && <Typography variant="h4">{source.title}</Typography>}
    <Typography
      variant="body1"
      sx={{ whiteSpace: 'pre-line', ...(lines ? clampToLines(lines) : {}) }}
    >
      {source.text}
    </Typography>
    <OpenButton source={source} />
  </Stack>
);

// A: a small number in the text. It opens a popover, or a sheet on a phone. The
// full list of sources is folded below the reply.
const ReplyA = ({ reply }: { reply: Reply }) => {
  const isPhone = useMediaQuery(theme.breakpoints.down('sm'));
  const [shown, setShown] = useState<{ id: string; el: HTMLElement } | null>(null);
  const [listed, setListed] = useState(false);
  const ids = citedIn(reply.text);
  const close = () => setShown(null);
  return (
    <Bubble>
      <ReplyText
        text={reply.text}
        mark={(id) => (
          <NumberMark
            n={ids.indexOf(id) + 1}
            active={shown?.id === id}
            onClick={(el) => setShown({ id, el })}
          />
        )}
      />
      <Button
        size="small"
        onClick={() => setListed(!listed)}
        endIcon={<ExpandMoreIcon sx={{ transform: listed ? 'rotate(180deg)' : 'none' }} />}
        sx={{ mt: 1, ml: -0.5 }}
      >
        {ids.length} {ids.length === 1 ? 'source' : 'sources'}
      </Button>
      <Collapse in={listed}>
        <Stack spacing={0.5}>
          {ids.map((id, i) => {
            const s = SOURCES[id];
            const { Icon } = KIND[s.kind];
            return (
              <ButtonBase
                key={id}
                onClick={(e) => setShown({ id, el: e.currentTarget })}
                sx={{
                  justifyContent: 'flex-start',
                  textAlign: 'left',
                  gap: 1,
                  p: 0.75,
                  borderRadius: 1,
                }}
              >
                <Typography variant="body2" sx={{ fontWeight: 600, minWidth: 14 }}>
                  {i + 1}
                </Typography>
                <Icon sx={{ fontSize: 16, color: 'text.secondary' }} />
                <Typography variant="body2" noWrap>
                  {KIND[s.kind].label} · {s.title ?? place(s)}
                </Typography>
              </ButtonBase>
            );
          })}
        </Stack>
      </Collapse>
      {isPhone ? (
        <ThemeProvider theme={{ ...theme, zIndex: { ...theme.zIndex, drawer: 1400 } }}>
          {/* BottomDrawer lies below dialogs by default, so it would open behind the chat. */}
          <BottomDrawer open={shown !== null} onClose={close}>
            {shown && <SourcePreview source={SOURCES[shown.id]} />}
          </BottomDrawer>
        </ThemeProvider>
      ) : (
        <Popover
          open={shown !== null}
          anchorEl={shown?.el}
          onClose={close}
          anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
          slotProps={{ paper: { sx: { width: 400, p: 2, mt: 0.5 } } }}
        >
          {shown && <SourcePreview source={SOURCES[shown.id]} lines={8} />}
        </Popover>
      )}
    </Bubble>
  );
};

// B: everything is on the page. Cards under the reply, grouped by Book; a number
// in the text points at its card, and the card itself is the link.
const ReplyB = ({ reply }: { reply: Reply }) => {
  const [active, setActive] = useState<string | null>(null);
  const cards = useRef<Record<string, HTMLElement | null>>({});
  const ids = citedIn(reply.text);
  const books = [...new Set(ids.map((id) => SOURCES[id].book))];
  const point = (id: string) => {
    setActive(id);
    cards.current[id]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  };
  return (
    <Box sx={{ minWidth: 0 }}>
      <Bubble>
        <ReplyText
          text={reply.text}
          mark={(id) => (
            <NumberMark n={ids.indexOf(id) + 1} active={active === id} onClick={() => point(id)} />
          )}
        />
      </Bubble>
      {books.map((book) => (
        <Box key={book} sx={{ mt: 1.5 }}>
          <Typography variant="eyebrow" sx={{ mb: 0.75 }}>
            {SOURCES[ids.find((id) => SOURCES[id].book === book)!].isCurrentBook
              ? 'From this book'
              : `From another book: ${book}`}
          </Typography>
          <Box
            sx={{
              display: 'grid',
              gap: 1,
              gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' },
            }}
          >
            {ids
              .filter((id) => SOURCES[id].book === book)
              .map((id) => {
                const s = SOURCES[id];
                return (
                  <ButtonBase
                    key={id}
                    href={destination(s)}
                    target="_blank"
                    ref={(el: HTMLElement | null) => {
                      cards.current[id] = el;
                    }}
                    sx={{
                      display: 'block',
                      textAlign: 'left',
                      p: 1.5,
                      borderRadius: 2,
                      bgcolor: 'background.paper',
                      border: 1,
                      borderColor: active === id ? 'primary.main' : 'divider',
                      boxShadow: active === id ? 2 : 0,
                    }}
                  >
                    <Stack direction="row" spacing={1} sx={{ alignItems: 'center', mb: 0.5 }}>
                      <Typography variant="body2" sx={{ fontWeight: 700 }}>
                        {ids.indexOf(id) + 1}
                      </Typography>
                      <KindLine source={{ ...s, isHighlighted: false }} />
                    </Stack>
                    <Typography variant="body2" color="text.secondary" noWrap>
                      {s.chapter}
                    </Typography>
                    <Typography variant="body2" sx={clampToLines(3)}>
                      {s.title ? `${s.title}: ${s.text}` : s.text}
                    </Typography>
                  </ButtonBase>
                );
              })}
          </Box>
        </Box>
      ))}
    </Box>
  );
};

// C: a chip in the text that already says where it points. It opens the whole
// source in a panel beside the chat, which covers the chat on a phone.
const ReplyC = ({
  reply,
  shown,
  onShow,
}: {
  reply: Reply;
  shown: string | null;
  onShow: (id: string) => void;
}) => (
  <Bubble>
    <ReplyText
      text={reply.text}
      mark={(id) => {
        const s = SOURCES[id];
        const { Icon } = KIND[s.kind];
        const chapterNumber = s.chapter.split('.')[0];
        const label = {
          text: `Ch. ${chapterNumber}`,
          highlight: 'Highlight',
          note: 'Note',
          digest: `AI summary, ch. ${chapterNumber}`,
        }[s.kind];
        return (
          <Chip
            component="span"
            icon={<Icon />}
            label={s.isCurrentBook ? label : `${s.book}, ${label}`}
            variant={shown === id ? 'filled' : 'outlined'}
            color={shown === id ? 'primary' : 'default'}
            onClick={() => onShow(id)}
            sx={{ mx: 0.25, height: 22, verticalAlign: 'middle' }}
          />
        );
      }}
    />
  </Bubble>
);

const SidePanel = ({ id, onClose }: { id: string; onClose: () => void }) => {
  const isPhone = useMediaQuery(theme.breakpoints.down('sm'));
  return (
    <Box
      sx={
        isPhone
          ? {
              position: 'fixed',
              inset: 0,
              zIndex: 1,
              bgcolor: 'background.default',
              p: 2,
              overflow: 'auto',
            }
          : {
              width: 320,
              flexShrink: 0,
              position: 'sticky',
              top: 16,
              alignSelf: 'flex-start',
              mt: 2,
              p: 2,
              borderRadius: 2,
              bgcolor: 'background.paper',
              boxShadow: 1,
            }
      }
    >
      {isPhone ? (
        <Button startIcon={<ArrowBackIcon />} onClick={onClose} sx={{ mb: 2 }}>
          Back to chat
        </Button>
      ) : (
        <IconButton
          size="small"
          aria-label="Close source"
          onClick={onClose}
          sx={{ position: 'absolute', top: 8, right: 8 }}
        >
          <CloseIcon />
        </IconButton>
      )}
      <SourcePreview source={SOURCES[id]} />
    </Box>
  );
};

const STEP_MS = 1800;

const Waiting = ({ wait, searches, step }: { wait: Wait; searches: string[]; step: number }) => {
  if (wait === 'spinner') return <CircularProgress size={24} />;
  if (wait === 'text')
    return (
      <Stack direction="row" spacing={1.5} role="status" sx={{ alignItems: 'center' }}>
        <CircularProgress size={20} />
        <Typography variant="body2" color="text.secondary">
          {step === 0
            ? 'Thinking...'
            : 'Still working. This can take a while if I search your books...'}
        </Typography>
      </Stack>
    );
  return (
    <Stack spacing={0.75} role="status">
      {searches.slice(0, step + 1).map((query, i) => (
        <Stack key={query} direction="row" spacing={1} sx={{ alignItems: 'center' }}>
          {i < step ? <SelectedIcon sx={{ fontSize: 16 }} /> : <CircularProgress size={14} />}
          <Typography variant="body2" color="text.secondary">
            Searching this book for "{query}"
          </Typography>
        </Stack>
      ))}
      {step >= searches.length && (
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
          <CircularProgress size={14} />
          <Typography variant="body2" color="text.secondary">
            Writing the reply...
          </Typography>
        </Stack>
      )}
    </Stack>
  );
};

const Chat = ({ variant, wait }: { variant: Variant; wait: Wait }) => {
  const [open, setOpen] = useState(true);
  const [input, setInput] = useState('');
  const [turns, setTurns] = useState<{ question: string; reply: Reply; done: boolean }[]>(
    REPLIES.slice(0, 2).map((reply) => ({ question: reply.question, reply, done: true }))
  );
  const [step, setStep] = useState(0);
  const [shown, setShown] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const pending = turns[turns.length - 1].done ? null : turns[turns.length - 1];

  useEffect(() => {
    if (!pending) return;
    const timer = setTimeout(() => {
      if (step <= pending.reply.searches.length - 1) setStep(step + 1);
      else setTurns((prev) => prev.map((turn) => ({ ...turn, done: true })));
    }, STEP_MS);
    return () => clearTimeout(timer);
  }, [pending, step]);

  const send = () => {
    if (pending) return;
    const reply = REPLIES[turns.length % REPLIES.length];
    setStep(0);
    setTurns([...turns, { question: input.trim() || reply.question, reply, done: false }]);
    setInput('');
    setTimeout(() => end.current?.scrollIntoView({ behavior: 'smooth' }), 250);
  };

  return (
    <>
      <Box sx={{ p: 4 }}>
        <Button variant="contained" onClick={() => setOpen(true)}>
          Open the chat
        </Button>
      </Box>
      <CommonDialog
        open={open}
        onClose={() => setOpen(false)}
        maxWidth={variant === 'C' && shown ? 'lg' : 'md'}
        title={<CommonDialogTitle>{`Discussion: ${CHAPTER}`}</CommonDialogTitle>}
        footerActions={
          <Box sx={{ flex: 1, pt: 1, pb: 6 }}>
            <AIChatMessageInput
              value={input}
              placeholder="Send anything, or nothing, for a canned reply"
              onChange={setInput}
              onSend={send}
              disabled={false}
              sendDisabled={pending !== null}
            />
          </Box>
        }
      >
        <Box sx={{ display: 'flex', gap: 3 }}>
          <Box
            sx={{ display: 'flex', flexDirection: 'column', gap: 2, my: 2, flex: 1, minWidth: 0 }}
          >
            {turns.map(({ question, reply, done }, i) => (
              <Box key={i} sx={{ display: 'contents' }}>
                <Box
                  sx={{
                    alignSelf: 'flex-end',
                    maxWidth: '80%',
                    p: 1.5,
                    borderRadius: 2,
                    bgcolor: 'primary.main',
                    color: 'primary.contrastText',
                  }}
                >
                  <Typography variant="body1">{question}</Typography>
                </Box>
                {!done ? (
                  <Waiting wait={wait} searches={reply.searches} step={step} />
                ) : variant === 'A' ? (
                  <ReplyA reply={reply} />
                ) : variant === 'B' ? (
                  <ReplyB reply={reply} />
                ) : (
                  <ReplyC reply={reply} shown={shown} onShow={setShown} />
                )}
              </Box>
            ))}
            <div ref={end} />
          </Box>
          {variant === 'C' && shown && <SidePanel id={shown} onClose={() => setShown(null)} />}
        </Box>
      </CommonDialog>
    </>
  );
};

/** Stands in for the page a source opens, in its own tab. */
const Destination = ({ source }: { source: Source }) => (
  <Box sx={{ maxWidth: 640, mx: 'auto', p: 3 }}>
    <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
      {source.kind === 'text'
        ? 'Stand-in for the Web Reader, opened at the cited text.'
        : `Stand-in for the page that exists today: ${KIND[source.kind].open.toLowerCase()}.`}{' '}
      The chat is still open in the other tab.
    </Typography>
    <Typography variant="body2">{source.book}</Typography>
    <Typography variant="pageTitle" sx={{ mb: 2 }}>
      {source.title ?? source.chapter}
    </Typography>
    {source.kind === 'text' && (
      <Typography sx={{ mb: 2 }}>Earlier text of the chapter, which was not cited.</Typography>
    )}
    <Typography
      sx={{
        whiteSpace: 'pre-line',
        ...(source.kind === 'text' && { bgcolor: theme.customColors.highlightBlue.light }),
      }}
    >
      {source.text}
    </Typography>
    {source.kind === 'text' && (
      <Typography sx={{ mt: 2 }}>Later text of the chapter, which was not cited.</Typography>
    )}
  </Box>
);

const params = new URLSearchParams(window.location.search);
const go = (changes: Record<string, string>) => {
  const next = new URLSearchParams(window.location.search);
  Object.entries(changes).forEach(([key, value]) => next.set(key, value));
  window.location.search = next.toString();
};

const Switcher = ({ variant, wait }: { variant: Variant; wait: Wait }) => {
  const keys = Object.keys(VARIANTS) as Variant[];
  const waits = Object.keys(WAITS) as Wait[];
  const turn = (by: number) =>
    go({ variant: keys[(keys.indexOf(variant) + by + keys.length) % keys.length] });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('input, textarea, [contenteditable]')) return;
      if (e.key === 'ArrowLeft') turn(-1);
      if (e.key === 'ArrowRight') turn(1);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });
  return (
    <Box
      // Keeps the dialog's focus trap and outside-click handling away from the bar.
      onMouseDown={(e) => e.stopPropagation()}
      sx={{
        position: 'fixed',
        bottom: 6,
        left: '50%',
        transform: 'translateX(-50%)',
        zIndex: 5000,
        display: 'flex',
        alignItems: 'center',
        gap: 0.5,
        px: 1,
        borderRadius: 8,
        bgcolor: '#111',
        color: '#fff',
        whiteSpace: 'nowrap',
        fontFamily: 'system-ui',
        fontSize: 13,
        '& .MuiButtonBase-root': { color: '#fff', minWidth: 0, minHeight: 0 },
      }}
    >
      <IconButton size="small" aria-label="Previous variant" onClick={() => turn(-1)}>
        <ArrowBackIcon fontSize="small" />
      </IconButton>
      <span>
        {variant} - {VARIANTS[variant]}
      </span>
      <IconButton size="small" aria-label="Next variant" onClick={() => turn(1)}>
        <ArrowForwardIcon fontSize="small" />
      </IconButton>
      <Button
        size="small"
        onClick={() => go({ wait: waits[(waits.indexOf(wait) + 1) % waits.length] })}
      >
        Wait: {WAITS[wait]}
      </Button>
      {window.self === window.top && (
        <Button size="small" onClick={() => go({ phone: params.get('phone') === '1' ? '0' : '1' })}>
          {params.get('phone') === '1' ? 'Desktop' : 'Phone'}
        </Button>
      )}
    </Box>
  );
};

const App = () => {
  const dest = params.get('dest');
  if (dest) return <Destination source={SOURCES[dest]} />;
  const variant = (params.get('variant') ?? 'A') as Variant;
  const wait = (params.get('wait') ?? 'text') as Wait;
  if (params.get('phone') === '1' && window.self === window.top) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', p: 2, pb: 7 }}>
        <iframe
          title="Phone"
          src={`?variant=${variant}&wait=${wait}&framed=1`}
          style={{ width: 390, height: 760, border: '8px solid #111', borderRadius: 32 }}
        />
        <Switcher variant={variant} wait={wait} />
      </Box>
    );
  }
  return (
    <>
      <Chat variant={variant} wait={wait} />
      {params.get('framed') !== '1' && <Switcher variant={variant} wait={wait} />}
    </>
  );
};

createRoot(document.getElementById('root')!).render(
  <ThemeProvider theme={theme}>
    <CssBaseline />
    <App />
  </ThemeProvider>
);
