import type { NoteWithLinks } from '@/api/generated/model';
import { useGetNotesForBookSuspense } from '@/api/generated/notes/notes.ts';
import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { EmptyStateText } from '@/components/EmptyStateText.tsx';
import { NoteKindChip } from '@/pages/BookPage/Notes/NoteKindChip.tsx';
import { Box, List, ListItemButton, ListItemText, Typography } from '@mui/material';
import { useTranslation } from 'react-i18next';

/** What the picked note gets linked to, named in the dialog's subtitle. */
type NoteLinkTargetKind = 'highlight' | 'chapter' | 'reflection';

interface NotePickerDialogProps {
  open: boolean;
  onClose: () => void;
  bookId: number;
  target: NoteLinkTargetKind;
  /** Notes the target may not link, left out of the choices. */
  excludedNoteIds?: number[];
  onSelect: (note: NoteWithLinks) => void;
}

interface NoteChoicesProps {
  bookId: number;
  excludedNoteIds: number[];
  onSelect: (note: NoteWithLinks) => void;
}

const NoteChoices = ({ bookId, excludedNoteIds, onSelect }: NoteChoicesProps) => {
  const { t } = useTranslation();
  const { data } = useGetNotesForBookSuspense(bookId);
  const choices = data.items.filter((note) => !excludedNoteIds.includes(note.id));

  if (choices.length === 0) {
    return <EmptyStateText>{t('notes.notePickerDialog.empty')}</EmptyStateText>;
  }

  return (
    <List>
      {choices.map((note) => (
        <ListItemButton key={note.id} onClick={() => onSelect(note)} sx={{ px: 0 }}>
          <ListItemText primary={note.title} />
          <NoteKindChip kind={note.kind} />
        </ListItemButton>
      ))}
    </List>
  );
};

export const NotePickerDialog = ({
  open,
  onClose,
  bookId,
  target,
  excludedNoteIds = [],
  onSelect,
}: NotePickerDialogProps) => {
  const { t } = useTranslation();

  return (
    <CommonDialog
      open={open}
      onClose={onClose}
      title={
        <Box>
          {t('notes.notePickerDialog.title')}
          <Typography variant="body2" sx={{ color: 'text.secondary' }}>
            {t(`notes.notePickerDialog.subtitle.${target}`)}
          </Typography>
        </Box>
      }
      maxWidth="sm"
    >
      <NoteChoices bookId={bookId} excludedNoteIds={excludedNoteIds} onSelect={onSelect} />
    </CommonDialog>
  );
};
