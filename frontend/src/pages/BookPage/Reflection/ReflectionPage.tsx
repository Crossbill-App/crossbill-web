import type {
  BookReflectionResponse,
  BookReflectionUpdateRequest,
  Note,
  NoteWithLinks,
} from '@/api/generated/model';
import { useGetNotesForBook } from '@/api/generated/notes/notes.ts';
import {
  getGetBookReflectionQueryKey,
  useGetBookReflection,
  useUpsertBookReflection,
} from '@/api/generated/reflections/reflections.ts';
import { Spinner } from '@/components/animations/Spinner.tsx';
import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { PageHeader } from '@/components/layout/PageHeader.tsx';
import {
  READING_STAGE_HINTS,
  type ReadingStageValue,
} from '@/components/readingStage/readingStages.ts';
import { SectionTitle } from '@/components/typography/SectionTitle.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useBookPage } from '@/pages/BookPage/BookPageContext';
import { BOOK_PAGE_LABELS } from '@/pages/BookPage/navigation/bookPageRoutes.ts';
import { NoteEditorDialog } from '@/pages/BookPage/Notes/NoteEditorDialog.tsx';
import { NoteViewDialog } from '@/pages/BookPage/Notes/NoteViewDialog.tsx';
import { EditIcon } from '@/theme/Icons.tsx';
import { markdownStyles } from '@/theme/theme';
import { Box, Button, Stack, Typography, useTheme } from '@mui/material';
import { useQueryClient } from '@tanstack/react-query';
import { compact } from 'lodash';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';
import { ReflectionNotesSection } from './ReflectionNotesSection.tsx';
import {
  REFLECTION_QUESTIONS,
  emptyReflection,
  type ReflectionQuestion,
} from './reflectionQuestions.ts';

/** Editing an existing answer opens the note dialog instead — see `answerEdit`. */
interface AnswerEditState {
  question: ReflectionQuestion;
  noteId: number;
}

const EditNoteButton = ({ onClick }: { onClick: () => void }) => {
  const { t } = useTranslation();

  return (
    <Box sx={{ position: 'absolute', top: 8, right: 8 }}>
      <IconButtonWithTooltip
        label={t('reflection.reflectionPage.editAnswer')}
        icon={<EditIcon fontSize="small" />}
        onClick={onClick}
      />
    </Box>
  );
};

const AnswerNote = ({ note, onEdit }: { note: NoteWithLinks; onEdit: () => void }) => {
  const theme = useTheme();

  return (
    <Box sx={{ bgcolor: 'action.hover', borderRadius: 1, px: 2, py: 1.5, position: 'relative' }}>
      <EditNoteButton onClick={onEdit} />
      <Box sx={{ ...markdownStyles(theme), pr: 4 }}>
        <ReactMarkdown>{note.body}</ReactMarkdown>
      </Box>
    </Box>
  );
};

const AnswerButton = ({ onClick }: { onClick: () => void }) => {
  const { t } = useTranslation();

  return (
    <Button variant="outlined" size="small" onClick={onClick}>
      {t('reflection.reflectionPage.answer')}
    </Button>
  );
};

export const ReflectionPage = () => {
  const { t } = useTranslation();
  const { book } = useBookPage();
  const bookId = book.id;
  const queryClient = useQueryClient();
  const mutationErrorHandler = useMutationErrorHandler();

  const queryKey = getGetBookReflectionQueryKey(bookId);
  const { data: reflection, isLoading } = useGetBookReflection(bookId);
  const { data: notesData } = useGetNotesForBook(bookId);
  const allNotes = notesData?.items ?? [];
  const notesById = new Map(allNotes.map((note) => [note.id, note]));

  const [newAnswer, setNewAnswer] = useState<ReflectionQuestion | null>(null);
  const [answerEdit, setAnswerEdit] = useState<AnswerEditState | null>(null);

  const server = reflection ?? emptyReflection(bookId);
  const answerNoteIds = compact(
    REFLECTION_QUESTIONS.map((question) => server[question.noteIdField])
  );

  const { mutate: save } = useUpsertBookReflection({
    mutation: {
      onSuccess: (updated) => {
        queryClient.setQueryData<BookReflectionResponse>(queryKey, updated);
      },
      onError: mutationErrorHandler(t('reflection.errors.saveReflection')),
    },
  });

  const persist = (overrides: Partial<BookReflectionUpdateRequest>) => {
    save({
      bookId,
      data: {
        what_is_it_about_note_id: server.what_is_it_about_note_id ?? null,
        what_does_it_say_note_id: server.what_does_it_say_note_id ?? null,
        do_i_agree_note_id: server.do_i_agree_note_id ?? null,
        so_what_note_id: server.so_what_note_id ?? null,
        note_ids: server.note_ids ?? [],
        ...overrides,
      },
    });
  };

  const handleCreated = (question: ReflectionQuestion, note: Note) => {
    persist({ [question.noteIdField]: note.id });
  };

  const handleNoteIdsChange = (noteIds: number[]) => {
    persist({ note_ids: noteIds });
  };

  const questionTitle = (question: ReflectionQuestion) =>
    t(`reflection.questions.${question.key}.title`);
  const questionGuidance = (question: ReflectionQuestion) => ({
    title: questionTitle(question),
    text: t(`reflection.questions.${question.key}.guide`),
  });

  const stageHint = book.reading_stage
    ? READING_STAGE_HINTS[book.reading_stage as ReadingStageValue]
    : undefined;

  return (
    <>
      <PageHeader title={BOOK_PAGE_LABELS.reflection} />
      {stageHint && (
        <Typography
          variant="body2"
          sx={{
            color: 'text.secondary',
            mb: 2,
            fontStyle: 'italic',
          }}
        >
          {stageHint}
        </Typography>
      )}

      {isLoading && <Spinner />}

      {!isLoading && (
        <Stack
          sx={{
            gap: 6,
          }}
        >
          {REFLECTION_QUESTIONS.map((question) => {
            const noteId = server[question.noteIdField];
            const answerNote = noteId != null ? notesById.get(noteId) : undefined;

            return (
              <Box key={question.noteIdField}>
                <SectionTitle gutterBottom={false} sx={{ mb: 0 }}>
                  {questionTitle(question)}
                </SectionTitle>
                <Typography
                  variant="body2"
                  sx={{
                    color: 'text.secondary',
                    mb: 2,
                  }}
                >
                  {t(`reflection.questions.${question.key}.guide`)}
                </Typography>

                {noteId != null && !answerNote && <Spinner size={24} />}

                {answerNote && (
                  <AnswerNote
                    note={answerNote}
                    onEdit={() => setAnswerEdit({ question, noteId: answerNote.id })}
                  />
                )}

                {noteId == null && <AnswerButton onClick={() => setNewAnswer(question)} />}

                {question.noteIdField === 'what_does_it_say_note_id' && (
                  <Box sx={{ mt: 2 }}>
                    <ReflectionNotesSection
                      bookId={bookId}
                      noteIds={server.note_ids ?? []}
                      answerNoteIds={answerNoteIds}
                      allNotes={allNotes}
                      onChange={handleNoteIdsChange}
                    />
                  </Box>
                )}
              </Box>
            );
          })}
        </Stack>
      )}

      {newAnswer && (
        <NoteEditorDialog
          open
          onClose={() => setNewAnswer(null)}
          initialKind="reflection"
          initialTitle={questionTitle(newAnswer)}
          guidance={questionGuidance(newAnswer)}
          onCreated={(note) => handleCreated(newAnswer, note)}
        />
      )}

      {answerEdit && (
        <NoteViewDialog
          noteId={answerEdit.noteId}
          initiallyEditing
          guidance={questionGuidance(answerEdit.question)}
          onClose={() => setAnswerEdit(null)}
        />
      )}
    </>
  );
};
