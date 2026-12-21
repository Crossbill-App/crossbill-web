import { ShowMoreButton } from '@/components/buttons/ShowMoreButton.tsx';
import { useOverflows } from '@/hooks/useOverflows.ts';
import { markdownStyles } from '@/theme/theme';
import { Box, useTheme } from '@mui/material';
import { useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import rehypeRaw from 'rehype-raw';
import rehypeSanitize from 'rehype-sanitize';

interface BookDescriptionProps {
  description: string | null;
}

const COLLAPSED_LINES = 3;

/**
 * The book's description, collapsed to a few lines under the header statistics.
 *
 * Publisher metadata arrives as HTML far more often than as Markdown, so
 * `rehypeRaw` renders the tags rather than showing them as text. That makes
 * `rehypeSanitize` mandatory rather than optional: the same field is editable
 * by the reader, so unsanitised raw HTML here would be stored XSS.
 */
export const BookDescription = ({ description }: BookDescriptionProps) => {
  const theme = useTheme();
  const [expanded, setExpanded] = useState(false);
  const clamped = useRef<HTMLDivElement>(null);
  const overflows = useOverflows(clamped, description, expanded);

  // Global search jumps straight from one book to the next, and the route
  // keeps `BookPage` mounted across the param change, so an expanded description
  // would carry both its state and its stale measurement into the new book.
  const [measured, setMeasured] = useState(description);
  if (description !== measured) {
    setMeasured(description);
    setExpanded(false);
  }

  if (!description?.trim()) return null;

  return (
    <Box sx={{ width: '100%', mb: 2 }}>
      <Box
        ref={clamped}
        sx={{
          ...markdownStyles(theme),
          color: 'text.secondary',
          ...(expanded
            ? {}
            : {
                display: '-webkit-box',
                WebkitLineClamp: COLLAPSED_LINES,
                WebkitBoxOrient: 'vertical',
                overflow: 'hidden',
              }),
        }}
      >
        <ReactMarkdown rehypePlugins={[rehypeRaw, rehypeSanitize]}>{description}</ReactMarkdown>
      </Box>
      {(overflows || expanded) && (
        <ShowMoreButton expanded={expanded} onToggle={() => setExpanded(!expanded)} />
      )}
    </Box>
  );
};
