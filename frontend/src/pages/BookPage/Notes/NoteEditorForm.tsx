import type { Note, NoteWithLinks, TagInBook } from '@/api/generated/model';
import { useCreateNote, useUpdateNote } from '@/api/generated/notes/notes.ts';
import { RHFTextField } from '@/components/inputs/RHFTextField.tsx';
import { TagInput } from '@/components/inputs/TagInput.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useRecordAnalyticsEventOnShow } from '@/lib/analytics.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { useBookPage } from '@/pages/BookPage/BookPageContext';
import { focusOnMount } from '@/utils/focusOnMount.ts';
import { Autocomplete, Box, MenuItem, TextField, Typography } from '@mui/material';
import { forwardRef, useEffect, useImperativeHandle, type ReactNode } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';

import { GistHelperText } from './GistHelperText';
import { useNoteTagField } from './hooks/useNoteTagField';
import { NOTE_KINDS, type NoteKindValue } from './noteKinds';

export interface NoteEditorFormHandle {
  submit: () => void;
}

export interface NoteGuidance {
  title: string;
  text: string;
}

interface NoteEditorFormProps {
  /** Drives the reset effect: form values are (re)initialised when this flips true. */
  open: boolean;
  /** Edit mode when set; create mode otherwise */
  note?: NoteWithLinks | null;
  initialChapterIds?: number[];
  initialHighlightIds?: number[];
  initialBody?: string;
  initialKind?: NoteKindValue;
  initialTitle?: string;
  /** Always-visible prompt shown above the form (e.g. a reflection question). */
  guidance?: NoteGuidance;
  /** Called after a successful create/update. */
  onSaved: () => void;
  /** Called with the created note after a successful create (not on update). */
  onCreated?: (note: Note) => void;
  /** Reports save-ability so the hosting dialog can render its footer buttons. */
  onStatusChange?: (status: { isSaving: boolean; canSave: boolean }) => void;
}

interface ChapterOption {
  id: number;
  name: string;
}

interface NoteFormValues {
  title: string;
  body: string;
  kind: NoteKindValue | '';
  chapters: ChapterOption[];
  tags: TagInBook[];
}

const EMPTY_FORM: NoteFormValues = { title: '', body: '', kind: '', chapters: [], tags: [] };

/**
 * The note create/edit form fields plus mutations, without a dialog shell.
 * Shared by `NoteEditorDialog` (create + standalone edit) and `NoteViewDialog`'s
 * in-place edit mode. The host renders the footer buttons and triggers save via
 * the imperative `submit` handle.
 */
export const NoteEditorForm = forwardRef<NoteEditorFormHandle, NoteEditorFormProps>(
  function NoteEditorForm(
    {
      open,
      note,
      initialChapterIds,
      initialHighlightIds,
      initialBody,
      initialKind,
      initialTitle,
      guidance,
      onSaved,
      onCreated,
      onStatusChange,
    },
    ref
  ) {
    const { t } = useTranslation();
    const { book } = useBookPage();
    const mutationErrorHandler = useMutationErrorHandler();
    const cache = useCacheEvents();
    useRecordAnalyticsEventOnShow(
      open
        ? { name: 'note_editor_opened', book_id: book.id, note: note ? 'existing' : 'new' }
        : null
    );

    const chapterOptions: ChapterOption[] = book.chapters.map((chapter) => ({
      id: chapter.id,
      name: chapter.name,
    }));

    const { control, handleSubmit, reset, watch } = useForm<NoteFormValues>({
      defaultValues: EMPTY_FORM,
    });

    useEffect(() => {
      if (!open) return;
      if (note) {
        reset({
          title: note.title,
          body: note.body,
          kind: (note.kind as NoteKindValue | null) ?? '',
          chapters: chapterOptions.filter((option) => note.chapter_ids.includes(option.id)),
          tags: book.tags.filter((tag) => note.tag_ids.includes(tag.id)),
        });
      } else {
        reset({
          ...EMPTY_FORM,
          title: initialTitle ?? '',
          body: initialBody ?? '',
          kind: initialKind ?? '',
          chapters: chapterOptions.filter((option) =>
            (initialChapterIds ?? []).includes(option.id)
          ),
        });
      }
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [open, note]);

    // `note` is undefined when creating, so the detail query is only refreshed
    // when editing an existing note — the view dialog then reflects edits at once.
    const invalidateNotes = () => cache.noteChanged(book.id, note?.id);

    const { resolveTags, isCreating: isCreatingTag } = useNoteTagField(book.id);

    const createMutation = useCreateNote({
      mutation: {
        onSuccess: (response) => {
          invalidateNotes();
          onCreated?.(response.note);
          onSaved();
        },
        onError: mutationErrorHandler(t('notes.errors.createNote')),
      },
    });
    const updateMutation = useUpdateNote({
      mutation: {
        onSuccess: () => {
          invalidateNotes();
          onSaved();
        },
        onError: mutationErrorHandler(t('notes.errors.updateNote')),
      },
    });

    const isSaving = createMutation.isPending || updateMutation.isPending;
    const canSave = watch('title').trim().length > 0 && !isSaving;

    const isGist = watch('kind') === 'gist';
    const bodyLength = watch('body').length;
    const gistHelperText: ReactNode = isGist ? (
      <GistHelperText length={bodyLength} message={t('notes.noteEditorForm.gistPrompt')} />
    ) : undefined;

    useEffect(() => {
      onStatusChange?.({ isSaving, canSave });
    }, [isSaving, canSave, onStatusChange]);

    // `mutate`, not `mutateAsync`: the mutations report failures through their
    // own `onError`, and an awaited rejection here would surface as an
    // unhandled promise rejection.
    const onSubmit = (values: NoteFormValues) => {
      const payload = {
        title: values.title.trim(),
        body: values.body,
        kind: values.kind === '' ? null : values.kind,
        chapter_ids: values.chapters.map((option) => option.id),
        highlight_ids: note?.highlight_ids ?? initialHighlightIds ?? [],
        tag_ids: values.tags.map((tag) => tag.id),
      };
      if (note) {
        updateMutation.mutate({ noteId: note.id, data: payload });
      } else {
        createMutation.mutate({ data: { ...payload, book_id: book.id } });
      }
    };

    useImperativeHandle(ref, () => ({
      submit: () => void handleSubmit(onSubmit)(),
    }));

    return (
      <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, pt: 1 }}>
        {guidance && (
          <Box
            sx={{
              bgcolor: 'action.hover',
              borderRadius: 1,
              px: 2,
              py: 1.5,
              mb: 2,
            }}
          >
            <Typography variant="subtitle2" sx={{ mb: 0.5 }}>
              {guidance.title}
            </Typography>
            <Typography
              variant="body2"
              sx={{
                color: 'text.secondary',
              }}
            >
              {guidance.text}
            </Typography>
          </Box>
        )}
        <RHFTextField
          name="title"
          control={control}
          label={t('notes.shared.title')}
          fullWidth
          inputRef={focusOnMount}
        />
        <RHFTextField
          name="kind"
          control={control}
          select
          label={t('notes.noteEditorForm.kindLabel')}
          fullWidth
        >
          <MenuItem value="">{t('notes.shared.none')}</MenuItem>
          {NOTE_KINDS.map((value) => (
            <MenuItem key={value} value={value}>
              {t(`notes.kinds.${value}`)}
            </MenuItem>
          ))}
        </RHFTextField>
        <RHFTextField
          name="body"
          control={control}
          label={t('notes.noteEditorForm.bodyLabel')}
          fullWidth
          multiline
          minRows={5}
          helperText={gistHelperText}
        />
        <Controller
          name="chapters"
          control={control}
          render={({ field }) => (
            <Autocomplete
              multiple
              options={chapterOptions}
              getOptionLabel={(option) => option.name}
              isOptionEqualToValue={(option, value) => option.id === value.id}
              value={field.value}
              onChange={(_, value) => field.onChange(value)}
              renderInput={(params) => (
                <TextField {...params} label={t('common.entities.chapters')} />
              )}
            />
          )}
        />
        <Controller
          name="tags"
          control={control}
          render={({ field }) => (
            <TagInput
              value={field.value}
              onChange={(newValue) => resolveTags(newValue, book.tags).then(field.onChange)}
              availableTags={book.tags}
              isProcessing={isCreatingTag}
            />
          )}
        />
      </Box>
    );
  }
);
