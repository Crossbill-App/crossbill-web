import type { BookDetails, Highlight } from '@/api/generated/model';
import { useDeleteNote, useGetNote, useGetNoteSuspense } from '@/api/generated/notes/notes.ts';
import { FadeInOut } from '@/components/animations/FadeInOut.tsx';
import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { CommonDialogTitle } from '@/components/dialogs/CommonDialogTitle.tsx';
import { ConfirmationDialog } from '@/components/dialogs/ConfirmationDialog.tsx';
import { ProgressBar } from '@/components/dialogs/ProgressBar.tsx';
import { useDialogHorizontalNavigation } from '@/components/dialogs/useDialogHorizontalNavigation.ts';
import { useSnackbar } from '@/context/SnackbarContext.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { useBookPage } from '@/pages/BookPage/BookPageContext';
import { markdownStyles } from '@/theme/theme';
import { copyUrlWithSearchParam } from '@/utils/clipboard.ts';
import { Box, Button, Chip, Stack, useTheme } from '@mui/material';
import { useNavigate } from '@tanstack/react-router';
import { useMemo, useRef, useState, type RefObject } from 'react';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';

import { NoteTabs } from './components/NoteTabs';
import { NoteToolbar } from './components/NoteToolbar';
import { useNoteLinks } from './hooks/useNoteLinks';
import { NoteEditorForm, type NoteEditorFormHandle, type NoteGuidance } from './NoteEditorForm';
import { NoteKindChip } from './NoteKindChip';

interface NoteViewDialogProps {
  /** Note to display; its full detail (with linked summaries) is fetched by id. */
  noteId: number;
  onClose: () => void;
  /** Position of the note in the parent's ordered list; enables prev/next navigation. */
  currentIndex?: number;
  totalCount?: number;
  onNavigate?: (newIndex: number) => void;
  /** Opens straight into the in-place editor, for entry points that mean "edit this". */
  initiallyEditing?: boolean;
  /** Always-visible prompt shown above the editor (e.g. a reflection question). */
  guidance?: NoteGuidance;
  /** Paged to a note whose detail is still loading; the previous one stays shown. */
  isPending?: boolean;
}

/**
 * Read-only note detail dialog that toggles into an in-place editor. Read mode
 * shows the full note (content first) with an action toolbar underneath;
 * clicking Edit swaps the same dialog to the note editor form. This is the one
 * surface for editing an existing note — entry points that mean "edit this"
 * open it with `initiallyEditing`, so the note's context is never lost behind a
 * second modal.
 *
 * Opened by note id (deep-linkable via the `noteId` URL param). Stays mounted
 * across prev/next navigation (mirroring the highlight dialog), so transient
 * state is reset explicitly when the viewed note changes.
 */
export const NoteViewDialog = ({
  noteId,
  onClose,
  currentIndex,
  totalCount,
  onNavigate,
  initiallyEditing = false,
  guidance,
  isPending = false,
}: NoteViewDialogProps) => {
  const { t } = useTranslation();
  const { book } = useBookPage();
  const mutationErrorHandler = useMutationErrorHandler();
  const cache = useCacheEvents();
  const navigate = useNavigate();

  // Navigating to another route drops the `noteId` param, so the note dialog
  // closes naturally as the target entity's deep link opens its dialog there.
  const handleOpenHighlight = (highlightId: number) => {
    void navigate({
      to: '/book/$bookId/highlights',
      params: { bookId: String(book.id) },
      search: { highlightId },
    });
  };

  const handleOpenChapter = (chapterId: number) => {
    void navigate({
      to: '/book/$bookId/structure',
      params: { bookId: String(book.id) },
      search: { chapterId },
    });
  };

  const [isEditing, setIsEditing] = useState(initiallyEditing);
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const formRef = useRef<NoteEditorFormHandle>(null);
  const [formStatus, setFormStatus] = useState({ isSaving: false, canSave: false });

  // The dialog stays mounted while navigating between notes, so transient
  // state must be reset explicitly when the viewed note changes.
  const [prevNoteId, setPrevNoteId] = useState(noteId);
  if (prevNoteId !== noteId) {
    setPrevNoteId(noteId);
    setIsEditing(initiallyEditing);
    setDeleteConfirmOpen(false);
  }

  const { navigation } = useDialogHorizontalNavigation({
    currentIndex: currentIndex ?? 0,
    totalCount: totalCount ?? 1,
    // Suspend navigation while editing so arrows/swipes can't discard edits.
    onNavigate: isEditing ? undefined : onNavigate,
  });

  // Outside the content boundary, so read without suspending; the content shares the query.
  const { data: titleNote } = useGetNote(noteId);

  const deleteMutation = useDeleteNote({
    mutation: {
      onSuccess: () => {
        cache.noteDeleted(book.id, noteId);
        setDeleteConfirmOpen(false);
        onClose();
      },
      onError: mutationErrorHandler(t('notes.errors.deleteNote')),
    },
  });

  // Copy a link that works from any context: `noteId` is only a validated
  // search param on the notes route, so build the URL on that route.
  const handleCopyLink = async () => {
    await copyUrlWithSearchParam(
      'noteId',
      noteId,
      `${window.location.origin}/book/${book.id}/notes`
    );
  };

  const handleConfirmDelete = () => {
    void deleteMutation.mutateAsync({ noteId });
  };

  const isDeleting = deleteMutation.isPending;

  // Only while editing: viewing has nothing to confirm, and the header's close
  // button is the way out.
  const footerActions = isEditing ? (
    <Box sx={{ display: 'flex', gap: 1 }}>
      <Button onClick={() => setIsEditing(false)} disabled={formStatus.isSaving}>
        {t('common.actions.cancel')}
      </Button>
      <Button
        variant="contained"
        onClick={() => formRef.current?.submit()}
        disabled={!formStatus.canSave}
      >
        {formStatus.isSaving ? t('common.status.saving') : t('common.actions.save')}
      </Button>
    </Box>
  ) : undefined;

  return (
    <CommonDialog
      open
      onClose={onClose}
      maxWidth="md"
      isLoading={isEditing ? formStatus.isSaving : isDeleting}
      headerElement={
        currentIndex !== undefined && totalCount !== undefined ? (
          <ProgressBar currentIndex={currentIndex} totalCount={totalCount} />
        ) : undefined
      }
      title={
        <CommonDialogTitle>
          {isEditing ? t('notes.shared.editNote') : (titleNote?.title ?? t('common.entities.note'))}
          <NoteKindChip kind={titleNote?.kind} sx={{ mb: 0.5, ml: 1 }} />
        </CommonDialogTitle>
      }
      footerActions={footerActions}
      navigation={navigation}
      isPending={isPending}
      contentKey={noteId}
      loadErrorMessage={t('notes.noteViewDialog.notFound')}
    >
      <Box
        sx={{
          mt: 2,
          mb: 2,
        }}
      >
        <NoteViewContent
          noteId={noteId}
          book={book}
          isEditing={isEditing}
          formRef={formRef}
          guidance={guidance}
          onSaved={() => setIsEditing(false)}
          onFormStatusChange={setFormStatus}
          onEdit={() => setIsEditing(true)}
          onCopyLink={() => void handleCopyLink()}
          onDelete={() => setDeleteConfirmOpen(true)}
          isDeleting={isDeleting}
          onOpenHighlight={handleOpenHighlight}
          onOpenChapter={handleOpenChapter}
        />
      </Box>

      <ConfirmationDialog
        open={deleteConfirmOpen}
        message={t('notes.noteViewDialog.deleteConfirm', { title: titleNote?.title ?? '' })}
        confirmText={t('common.actions.delete')}
        confirmColor="error"
        onConfirm={handleConfirmDelete}
        onClose={() => setDeleteConfirmOpen(false)}
        isLoading={isDeleting}
      />
    </CommonDialog>
  );
};

interface NoteViewContentProps {
  noteId: number;
  book: BookDetails;
  isEditing: boolean;
  formRef: RefObject<NoteEditorFormHandle | null>;
  guidance?: NoteGuidance;
  onSaved: () => void;
  onFormStatusChange: (status: { isSaving: boolean; canSave: boolean }) => void;
  onEdit: () => void;
  onCopyLink: () => void;
  onDelete: () => void;
  isDeleting: boolean;
  onOpenHighlight: (highlightId: number) => void;
  onOpenChapter: (chapterId: number) => void;
}

/** The note's detail, read inside the dialog's boundary so loading it suspends there. */
const NoteViewContent = ({
  noteId,
  book,
  isEditing,
  formRef,
  guidance,
  onSaved,
  onFormStatusChange,
  onEdit,
  onCopyLink,
  onDelete,
  isDeleting,
  onOpenHighlight,
  onOpenChapter,
}: NoteViewContentProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const { showSnackbar } = useSnackbar();
  const noteLinks = useNoteLinks({ bookId: book.id });
  const { data: note } = useGetNoteSuspense(noteId);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(note.body);
    showSnackbar(t('notes.noteViewDialog.copied'), 'success');
  };

  const chapters = note.chapters ?? [];
  const tags = note.tags ?? [];
  // The note detail returns lightweight highlight summaries; resolve them to the
  // full Highlight objects already loaded on the book so we can render HighlightCard.
  const highlights = useMemo<Highlight[]>(() => {
    if (!note.highlights?.length) return [];
    const byId = new Map<number, Highlight>();
    for (const chapter of book.chapters) {
      for (const highlight of chapter.highlights) {
        byId.set(highlight.id, highlight);
      }
    }
    return note.highlights
      .map((summary) => byId.get(summary.id))
      .filter((highlight): highlight is Highlight => highlight !== undefined);
  }, [book.chapters, note]);

  return (
    <>
      {isEditing ? (
        <NoteEditorForm
          ref={formRef}
          open={isEditing}
          note={note}
          guidance={guidance}
          onSaved={onSaved}
          onStatusChange={onFormStatusChange}
        />
      ) : (
        <FadeInOut ekey={noteId}>
          <Stack
            sx={{
              gap: 2,
            }}
          >
            <Box>
              {note.body && (
                <Box sx={markdownStyles(theme)}>
                  <ReactMarkdown>{note.body}</ReactMarkdown>
                </Box>
              )}
              <Box
                sx={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 2,
                  mt: 2,
                  mb: 2,
                }}
              >
                <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 0.5 }}>
                  {tags.map((tag) => (
                    <Chip key={`tag-${tag.id}`} variant="outlined" label={`#${tag.name}`} />
                  ))}
                </Stack>
                <NoteToolbar
                  onCopyLink={onCopyLink}
                  onEdit={onEdit}
                  onCopy={() => void handleCopy()}
                  onDelete={onDelete}
                  disabled={isDeleting}
                />
              </Box>
            </Box>
            <NoteTabs
              note={note}
              bookId={book.id}
              highlights={highlights}
              chapters={chapters}
              onOpenHighlight={onOpenHighlight}
              onOpenChapter={onOpenChapter}
              onUnlinkHighlight={(highlightId) => noteLinks.unlinkHighlight(note, highlightId)}
              onUnlinkChapter={(chapterId) => noteLinks.unlinkChapter(note, chapterId)}
              disabled={isDeleting || noteLinks.isPending}
            />
          </Stack>
        </FadeInOut>
      )}
    </>
  );
};
