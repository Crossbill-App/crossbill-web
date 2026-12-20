import type { NoteUpdateRequestKind, NoteWithLinks } from '@/api/generated/model';
import { useCreateNote, useDeleteNote, useUpdateNote } from '@/api/generated/notes/notes.ts';
import { SavedIndicator } from '@/components/SavedIndicator.tsx';
import { useSnackbar } from '@/context/SnackbarContext.tsx';
import { useCommitOnBlur } from '@/hooks/useCommitOnBlur.ts';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useResetOnChange } from '@/hooks/useResetOnChange.ts';
import { useSaveStatus } from '@/hooks/useSaveStatus.ts';
import { recordAnalyticsEvent } from '@/lib/analytics.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { useBookPage } from '@/pages/BookPage/BookPageContext';
import { GistHelperText } from '@/pages/BookPage/Notes/GistHelperText.tsx';
import { ButtonBase, TextField, Typography } from '@mui/material';
import { find } from 'lodash';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

interface ExistingGistTextProps {
  text: string;
  onEdit: () => void;
}

const ExistingGistText = ({ text, onEdit }: ExistingGistTextProps) => (
  <ButtonBase
    onClick={onEdit}
    sx={{
      display: 'flex',
      justifyContent: 'flex-start',
      textAlign: 'left',
      borderRadius: 1,
      px: 1,
      mx: -1,
      py: 0.5,
      '&:hover': { bgcolor: 'action.hover' },
    }}
  >
    <Typography sx={{ fontStyle: 'italic' }} variant="body1">
      {text}
    </Typography>
  </ButtonBase>
);

interface ChapterGistSectionProps {
  chapterId: number;
  chapterName: string;
  notes: NoteWithLinks[];
}

export const ChapterGistSection = ({ chapterId, chapterName, notes }: ChapterGistSectionProps) => {
  const { t } = useTranslation();
  const { book } = useBookPage();
  const cache = useCacheEvents();
  const { showSnackbar } = useSnackbar();
  const mutationErrorHandler = useMutationErrorHandler();

  const gist = find(notes, (note) => note.kind === 'gist') ?? null;
  const savedBody = gist?.body ?? '';

  const [isEditing, setIsEditing] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);
  const saveStatus = useSaveStatus();

  // Leaving the window blurs the field but keeps it the active element, and
  // coming back focuses it again: that is no new opening.
  const blurredWithTheWindow = useRef(false);
  const field = useCommitOnBlur({
    saved: savedBody,
    onCommit: (body) => {
      saveStatus.saving();
      save(body);
    },
    onBlur: () => setIsEditing(false),
    onCancel: () => setIsEditing(false),
  });

  useResetOnChange([chapterId], () => {
    field.revert();
    setIsEditing(false);
    setSaveFailed(false);
    saveStatus.reset();
  });

  const failed = (message: string) => (error: unknown) => {
    mutationErrorHandler(message)(error);
    saveStatus.reset();
    setSaveFailed(true);
    setIsEditing(true);
    // The save never landed, so leaving the field again should retry it.
    field.allowRecommit();
  };

  const saved = () => {
    setSaveFailed(false);
    saveStatus.saved();
    cache.noteChanged(book.id, gist?.id);
  };

  const createMutation = useCreateNote({
    mutation: {
      onSuccess: saved,
      onError: failed(t('structure.chapterDetail.gist.errors.save')),
    },
  });
  const updateMutation = useUpdateNote({
    mutation: {
      onSuccess: saved,
      onError: failed(t('structure.chapterDetail.gist.errors.save')),
    },
  });
  const deleteMutation = useDeleteNote({
    mutation: {
      onSuccess: (_data, variables) => {
        saveStatus.reset();
        cache.noteDeleted(book.id, variables.noteId);
        showSnackbar(t('structure.chapterDetail.gist.deleted'), 'info');
      },
      onError: failed(t('structure.chapterDetail.gist.errors.delete')),
    },
  });

  function save(body: string) {
    if (body.trim() === '') {
      if (gist) deleteMutation.mutate({ noteId: gist.id });
      else field.revert();
      return;
    }

    if (gist) {
      // A full replace: everything but the body is carried over, so a gist that
      // was given tags or extra chapters in the note dialog keeps them.
      updateMutation.mutate({
        noteId: gist.id,
        data: {
          title: gist.title,
          body,
          kind: gist.kind as NoteUpdateRequestKind,
          chapter_ids: gist.chapter_ids,
          highlight_ids: gist.highlight_ids,
          tag_ids: gist.tag_ids,
        },
      });
    } else {
      createMutation.mutate({
        data: {
          book_id: book.id,
          title: chapterName,
          body,
          kind: 'gist',
          chapter_ids: [chapterId],
          highlight_ids: [],
          tag_ids: [],
        },
      });
    }
  }

  return (
    <>
      <Typography variant="body1" sx={{ fontWeight: 600, color: 'primary.main', py: 1.5 }}>
        {t('structure.chapterDetail.gist.heading')}
      </Typography>
      {gist && !isEditing ? (
        <ExistingGistText text={field.value} onEdit={() => setIsEditing(true)} />
      ) : (
        <TextField
          fullWidth
          multiline
          minRows={2}
          size="small"
          disabled={createMutation.isPending}
          autoFocus={isEditing}
          error={saveFailed}
          placeholder={t('structure.chapterDetail.gist.placeholder')}
          {...field.inputProps}
          onFocus={() => {
            field.inputProps.onFocus();
            if (!blurredWithTheWindow.current) {
              recordAnalyticsEvent({
                name: 'gist_editor_opened',
                book_id: book.id,
                chapter_id: chapterId,
              });
            }
            blurredWithTheWindow.current = false;
          }}
          onBlur={(event) => {
            blurredWithTheWindow.current = document.activeElement === event.currentTarget;
            field.inputProps.onBlur();
          }}
          helperText={
            <GistHelperText
              length={field.value.length}
              message={saveFailed ? t('structure.chapterDetail.gist.notSaved') : undefined}
            />
          }
        />
      )}
      <SavedIndicator status={saveStatus.status} />
    </>
  );
};
