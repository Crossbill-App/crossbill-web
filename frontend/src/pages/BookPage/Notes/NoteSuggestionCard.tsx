import type { Highlight, Note } from '@/api/generated/model';
import { ExpandableText } from '@/components/ExpandableText.tsx';
import { SavedChip } from '@/pages/BookPage/common/SavedChip.tsx';
import { SourceHighlight } from '@/pages/BookPage/common/SourceHighlight.tsx';
import { markdownStyles } from '@/theme/theme';
import { Box, Button, Stack, Typography, useTheme } from '@mui/material';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';

import { NoteKindChip } from './NoteKindChip';

const COLLAPSED_BODY_LINES = 8;

interface NoteSuggestionCardProps {
  note: Pick<Note, 'title' | 'body' | 'kind'>;
  highlights: Highlight[];
  isSaved: boolean;
  onSave: () => void;
  onReject: () => void;
}

export const NoteSuggestionCard = ({
  note,
  highlights,
  isSaved,
  onSave,
  onReject,
}: NoteSuggestionCardProps) => {
  const { t } = useTranslation();
  const theme = useTheme();

  return (
    <Stack sx={{ gap: 1, px: 2.5, py: 1.5, border: 1, borderColor: 'divider', borderRadius: 0.75 }}>
      <Typography variant="h3">{note.title}</Typography>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
        <NoteKindChip kind={note.kind} />
        {isSaved && <SavedChip />}
      </Box>
      {note.body && (
        <Box>
          <ExpandableText text={note.body} lines={COLLAPSED_BODY_LINES}>
            <Box sx={markdownStyles(theme)}>
              <ReactMarkdown>{note.body}</ReactMarkdown>
            </Box>
          </ExpandableText>
        </Box>
      )}
      {highlights.map(({ id, text }) => (
        <SourceHighlight key={id} text={text} />
      ))}
      {!isSaved && (
        <Box sx={{ display: 'flex', justifyContent: 'flex-end', gap: 1 }}>
          <Button size="small" onClick={onReject}>
            {t('notes.suggestions.reject')}
          </Button>
          <Button size="small" variant="contained" onClick={onSave}>
            {t('common.actions.save')}
          </Button>
        </Box>
      )}
    </Stack>
  );
};
