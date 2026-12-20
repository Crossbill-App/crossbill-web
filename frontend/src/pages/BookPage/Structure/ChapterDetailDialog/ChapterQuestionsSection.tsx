import { getGetBookDigestsQueryKey, useUpdateDigestAnswers } from '@/api/generated/digest/digest';
import type {
  ChapterDigestResponse,
  CollectionResponseChapterDigestResponse,
} from '@/api/generated/model';
import { AIFeature } from '@/components/features/AIFeature.tsx';
import { SavedIndicator } from '@/components/SavedIndicator.tsx';
import { useCommitOnBlur } from '@/hooks/useCommitOnBlur.ts';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useSaveStatus } from '@/hooks/useSaveStatus.ts';
import { recordAnalyticsEvent } from '@/lib/analytics.ts';
import { Box, Stack, TextField, Typography } from '@mui/material';
import { useQueryClient } from '@tanstack/react-query';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

interface SaveCallbacks {
  onSuccess: () => void;
  onError: () => void;
}

interface DigestAnswerFieldProps {
  question: string;
  savedAnswer: string;
  onSave: (answer: string, callbacks: SaveCallbacks) => void;
}

const DigestAnswerField = ({ question, savedAnswer, onSave }: DigestAnswerFieldProps) => {
  const { t } = useTranslation();
  const saveStatus = useSaveStatus();

  function save(answer: string) {
    saveStatus.saving();
    onSave(answer, {
      onSuccess: saveStatus.saved,
      onError: () => {
        saveStatus.reset();
        field.allowRecommit();
      },
    });
  }

  const field = useCommitOnBlur({ saved: savedAnswer, onCommit: save, submitOnEnter: false });

  return (
    <Box sx={{ pt: 1 }}>
      <Typography variant="body2" sx={{ fontWeight: 600, mb: 1.5 }}>
        {question}
      </Typography>
      <TextField
        multiline
        minRows={2}
        fullWidth
        size="small"
        placeholder={t('structure.chapterDetail.questions.answerPlaceholder')}
        {...field.inputProps}
      />
      <SavedIndicator status={saveStatus.status} sx={{ textAlign: 'right', mt: 0.5 }} />
    </Box>
  );
};

interface ChapterQuestionsSectionProps {
  chapterId: number;
  bookId: number;
  digestSummary?: ChapterDigestResponse;
}

export const ChapterQuestionsSection = ({
  chapterId,
  bookId,
  digestSummary,
}: ChapterQuestionsSectionProps) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const mutationErrorHandler = useMutationErrorHandler();

  const answers = useMemo<Record<number, string>>(() => {
    if (!digestSummary) return {};
    return Object.fromEntries(digestSummary.questions.map((q, index) => [index, q.user_answer]));
  }, [digestSummary]);

  const queryKey = getGetBookDigestsQueryKey(bookId);

  const { mutate: saveAnswers } = useUpdateDigestAnswers({
    mutation: {
      onError: mutationErrorHandler(t('structure.chapterDetail.questions.errors.saveAnswer')),
      onSuccess: (updatedChapter, { chapterId: answeredChapterId, data }) => {
        if (data.answers.some(({ user_answer }) => user_answer.trim() !== '')) {
          recordAnalyticsEvent({
            name: 'chapter_digest_question_answered',
            book_id: bookId,
            chapter_id: answeredChapterId,
          });
        }
        queryClient.setQueryData<CollectionResponseChapterDigestResponse>(queryKey, (old) => {
          if (!old) return old;
          return {
            ...old,
            items: old.items.map((item) =>
              item.chapter_id === updatedChapter.chapter_id
                ? { ...item, questions: updatedChapter.questions }
                : item
            ),
          };
        });
      },
    },
  });

  // The endpoint patches by question index, so one field's save leaves the
  // other answers as they are.
  const handleAnswerSave = (index: number, answer: string, callbacks: SaveCallbacks) => {
    saveAnswers(
      { chapterId, data: { answers: [{ question_index: index, user_answer: answer }] } },
      callbacks
    );
  };

  return (
    <>
      <AIFeature>
        {(!digestSummary || digestSummary.questions.length === 0) && (
          <Typography
            variant="body2"
            sx={{
              color: 'text.secondary',
            }}
          >
            {t('structure.chapterDetail.questions.noQuestions')}
          </Typography>
        )}

        {digestSummary && digestSummary.questions.length > 0 && (
          <Stack>
            {digestSummary.questions.map((q, index) => (
              <DigestAnswerField
                // Keyed by chapter as well, so navigating chapters starts the
                // fields fresh rather than carrying one chapter's text over.
                key={`${chapterId}-${index}`}
                question={q.question}
                savedAnswer={answers[index] ?? ''}
                onSave={(answer, callbacks) => handleAnswerSave(index, answer, callbacks)}
              />
            ))}
          </Stack>
        )}
      </AIFeature>
    </>
  );
};
