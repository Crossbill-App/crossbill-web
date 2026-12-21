import type { ChapterInBook } from '@/api/generated/model';
import { CollapseChevron } from '@/components/CollapseChevron.tsx';
import { CountWithIcon } from '@/components/CountWithIcon.tsx';
import { FlashcardsIcon, HighlightsIcon, NotesIcon } from '@/theme/Icons.tsx';
import { Box, ButtonBase, Collapse, IconButton, Typography, type Theme } from '@mui/material';
import { sumBy } from 'lodash';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ChapterReadIndicator, type ReadMark } from './ChapterReadIndicator';
import { DigestQuestionsIndicator } from './DigestQuestionsIndicator';
import type { QuestionCount } from './digestQuestions';

interface ChapterAccordionProps {
  chapter: ChapterInBook;
  childrenByParentId: Map<number | null, ChapterInBook[]>;
  gistByChapterId: Map<number, string>;
  /** Notes linked to each chapter, matching what the chapter dialog's Notes tab counts. */
  noteCountByChapterId: Map<number, number>;
  /** Answered and total Chapter Digest questions, for chapters with a digest. */
  questionCountByChapterId: Map<number, QuestionCount>;
  bookId: number;
  depth?: number;
  hasLatestReadingOffset: boolean;
  /**
   * Ids of chapters on the current reading path, derived once from
   * unfiltered document order (see `StructurePage`). Membership, not sibling
   * position, is what decides "current" — a search filters and re-sorts
   * `childrenByParentId`, so peeking at the next rendered sibling would not
   * mean the next chapter in the book.
   */
  currentChapterIds: Set<number>;
  preExpanded?: boolean;
  onChapterClick?: (chapterId: number) => void;
}

const readMarkOf = (chapter: ChapterInBook, isCurrent: boolean): ReadMark => {
  return isCurrent ? 'current' : chapter.read_state;
};

const GistLine = ({ gist }: { gist: string }) => (
  <Typography
    variant="body2"
    sx={{
      color: 'text.secondary',
      display: '-webkit-box',
      WebkitLineClamp: 2,
      WebkitBoxOrient: 'vertical',
      overflow: 'hidden',
    }}
  >
    {gist}
  </Typography>
);

const ChapterLabel = ({
  chapter,
  gist,
  readMark,
}: {
  chapter: ChapterInBook;
  gist?: string;
  readMark?: ReadMark;
}) => (
  <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1, minWidth: 0 }}>
    {readMark && (
      <Box
        sx={{
          typography: 'body1',
          height: '1lh',
          display: 'flex',
          alignItems: 'center',
          flexShrink: 0,
        }}
      >
        <ChapterReadIndicator status={readMark} chapterName={chapter.name} />
      </Box>
    )}
    <Box sx={{ minWidth: 0, textAlign: 'left' }}>
      <Typography variant="body1" sx={{ fontWeight: 600 }}>
        {chapter.name}
      </Typography>
      {gist && <GistLine gist={gist} />}
    </Box>
  </Box>
);

const ChapterCounts = ({
  chapter,
  noteCount,
  questionCount,
}: {
  chapter: ChapterInBook;
  noteCount: number;
  questionCount?: QuestionCount;
}) => (
  <Box
    sx={{
      display: 'flex',
      alignItems: 'center',
      gap: 1.5,
      color: 'text.secondary',
      typography: 'caption',
    }}
  >
    <CountWithIcon icon={HighlightsIcon} count={chapter.highlights.length} unit="highlights" />
    <CountWithIcon icon={NotesIcon} count={noteCount} unit="notes" />
    <CountWithIcon
      icon={FlashcardsIcon}
      count={sumBy(chapter.highlights, (h) => h.flashcards.length)}
      unit="flashcards"
    />
    {questionCount && (
      <DigestQuestionsIndicator questionCount={questionCount} chapterName={chapter.name} />
    )}
  </Box>
);

const rowSx = (depth: number) => (theme: Theme) => ({
  ml: theme.spacing(depth * 2),
  borderBottom: '1px solid',
  borderColor: 'divider',
  display: 'flex',
  alignItems: 'center',
  '&:last-of-type': {
    borderBottom: depth > 0 ? 'none' : '1px solid',
    borderColor: 'divider',
  },
});

/** Shared geometry, so a parent row and a leaf row are the same height. */
const rowBodySx = (theme: Theme) => ({
  flex: 1,
  minWidth: 0,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  gap: 1,
  py: theme.spacing(1),
  px: theme.spacing(2),
  minHeight: 48,
});

const hoverSx = {
  transition: 'background-color 0.2s ease',
  '@media (hover: hover)': {
    '&:hover': { bgcolor: 'action.hover' },
  },
};

interface ChapterRowProps {
  chapter: ChapterInBook;
  gist?: string;
  noteCount: number;
  questionCount?: QuestionCount;
  depth: number;
  readMark?: ReadMark;
  onOpen: () => void;
}

/** A chapter with no children: the whole row opens it, nothing competes. */
const LeafChapterRow = ({
  chapter,
  gist,
  noteCount,
  questionCount,
  depth,
  readMark,
  onOpen,
}: ChapterRowProps) => (
  <Box sx={rowSx(depth)}>
    <ButtonBase onClick={onOpen} sx={[rowBodySx, hoverSx]}>
      <ChapterLabel chapter={chapter} gist={gist} readMark={readMark} />
      <ChapterCounts chapter={chapter} noteCount={noteCount} questionCount={questionCount} />
    </ButtonBase>
  </Box>
);

interface ParentChapterRowProps extends ChapterRowProps {
  expanded: boolean;
  onToggle: () => void;
  childrenId: string;
}

/**
 * A chapter with children, which has two things to offer and so splits the row
 * between them: the title opens the chapter, everything else works the
 * children list. Both actions have their own focusable control — the title and
 * the chevron — and the row's own handler is a mouse convenience on top of
 * them, which is why it sits on a plain container rather than a button.
 */
const ParentChapterRow = ({
  chapter,
  gist,
  noteCount,
  questionCount,
  depth,
  readMark,
  onOpen,
  expanded,
  onToggle,
  childrenId,
}: ParentChapterRowProps) => {
  const { t } = useTranslation();

  return (
    <Box sx={[rowSx(depth), { cursor: 'pointer' }]} onClick={onToggle}>
      <Box sx={rowBodySx}>
        <ButtonBase
          onClick={(event) => {
            event.stopPropagation();
            onOpen();
          }}
          sx={[{ borderRadius: 1, mx: -0.5, px: 0.5, minWidth: 0 }, hoverSx]}
        >
          <ChapterLabel chapter={chapter} gist={gist} readMark={readMark} />
        </ButtonBase>
        <ChapterCounts chapter={chapter} noteCount={noteCount} questionCount={questionCount} />
      </Box>
      <IconButton
        onClick={(event) => {
          event.stopPropagation();
          onToggle();
        }}
        aria-label={
          expanded
            ? t('structure.chapterAccordion.collapse', { chapterName: chapter.name })
            : t('structure.chapterAccordion.expand', { chapterName: chapter.name })
        }
        aria-expanded={expanded}
        aria-controls={childrenId}
        sx={{ mr: 1 }}
      >
        <CollapseChevron isExpanded={expanded} />
      </IconButton>
    </Box>
  );
};

export const ChapterAccordion = ({
  chapter,
  childrenByParentId,
  gistByChapterId,
  noteCountByChapterId,
  questionCountByChapterId,
  bookId,
  depth = 0,
  hasLatestReadingOffset,
  currentChapterIds,
  preExpanded = false,
  onChapterClick,
}: ChapterAccordionProps) => {
  const isCurrent = currentChapterIds.has(chapter.id);
  const readMark = hasLatestReadingOffset ? readMarkOf(chapter, isCurrent) : undefined;
  const [expanded, setExpanded] = useState(isCurrent || !hasLatestReadingOffset || preExpanded);
  const childrenId = useId();

  const childChapters = childrenByParentId.get(chapter.id) ?? [];
  const isLeaf = childChapters.length === 0;
  const gist = gistByChapterId.get(chapter.id);
  const noteCount = noteCountByChapterId.get(chapter.id) ?? 0;
  const questionCount = questionCountByChapterId.get(chapter.id);

  return (
    <Box>
      {isLeaf ? (
        <LeafChapterRow
          chapter={chapter}
          gist={gist}
          noteCount={noteCount}
          questionCount={questionCount}
          depth={depth}
          readMark={readMark}
          onOpen={() => onChapterClick?.(chapter.id)}
        />
      ) : (
        <ParentChapterRow
          chapter={chapter}
          gist={gist}
          noteCount={noteCount}
          questionCount={questionCount}
          depth={depth}
          readMark={readMark}
          onOpen={() => onChapterClick?.(chapter.id)}
          expanded={expanded}
          onToggle={() => setExpanded(!expanded)}
          childrenId={childrenId}
        />
      )}

      {!isLeaf && (
        <Collapse in={expanded} id={childrenId} unmountOnExit>
          {childChapters.map((child) => (
            <ChapterAccordion
              key={child.id}
              chapter={child}
              childrenByParentId={childrenByParentId}
              gistByChapterId={gistByChapterId}
              noteCountByChapterId={noteCountByChapterId}
              questionCountByChapterId={questionCountByChapterId}
              bookId={bookId}
              depth={depth + 1}
              hasLatestReadingOffset={hasLatestReadingOffset}
              currentChapterIds={currentChapterIds}
              preExpanded={preExpanded}
              onChapterClick={onChapterClick}
            />
          ))}
        </Collapse>
      )}
    </Box>
  );
};
