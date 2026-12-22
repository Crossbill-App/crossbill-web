import { ExpandableText } from '@/components/ExpandableText.tsx';
import { markdownStyles } from '@/theme/theme';
import { Box, useTheme } from '@mui/material';
import ReactMarkdown from 'react-markdown';
import rehypeRaw from 'rehype-raw';
import rehypeSanitize from 'rehype-sanitize';

interface BookDescriptionProps {
  description: string | null;
}

/** From `lg` up the description sits beside the cover, which leaves room for more. */
const COLLAPSED_LINES = { xs: 3, lg: 5 };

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

  if (!description?.trim()) return null;

  return (
    <Box sx={{ width: '100%', mb: 2 }}>
      <ExpandableText text={description} lines={COLLAPSED_LINES}>
        <Box sx={{ ...markdownStyles(theme), color: 'text.secondary' }}>
          <ReactMarkdown rehypePlugins={[rehypeRaw, rehypeSanitize]}>{description}</ReactMarkdown>
        </Box>
      </ExpandableText>
    </Box>
  );
};
