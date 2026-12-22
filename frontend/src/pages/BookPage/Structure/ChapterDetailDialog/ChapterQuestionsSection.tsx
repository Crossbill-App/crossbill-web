import { getGetBookDigestsQueryKey, useUpdateDigestAnswers } from '@/api/generated/digest/digest';
import type {
  ChapterDigestResponse,
  CollectionResponseChapterDigestResponse,
} from '@/api/generated/model';
import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { AIFeature } from '@/components/features/AIFeature.tsx';
import { SavedIndicator } from '@/components/SavedIndicator.tsx';
import { useCommitOnBlur } from '@/hooks/useCommitOnBlur.ts';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useSaveStatus } from '@/hooks/useSaveStatus.ts';
import { recordAnalyticsEvent } from '@/lib/analytics.ts';
import { DiscussionIcon } from '@/theme/Icons.tsx';
import { ICON_SIZE } from '@/theme/iconSizes.ts';
import { Box, Stack, TextField, Typography } from '@mui/material';
import { useQueryClient } from '@tanstack/react-query';
import { useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { isAnswered } from '../digestQuestions';

interface DigestAnswerFieldProps {
  question: string;
  savedAnswer: string;
  onSave: (answer: string) => Promise<unknown>;
  onDiscuss: () => void;
}

const DigestAnswerField = ({
  question,
  savedAnswer,
  onSave,
  onDiscuss,
}: DigestAnswerFieldProps) => {
  const { t } = useTranslation();
  const saveStatus = useSaveStatus();
  // Whether the question is answered once the save in flight settles; null while none is.
  const answeredAfterSave = useRef<Promise<boolean> | null>(null);

  function save(answer: string) {
    saveStatus.saving();
    const saving = onSave(answer).then(
      () => {
        saveStatus.saved();
        return isAnswered(answer);
      },
      () => {
        saveStatus.reset();
        field.allowRecommit();
        return false;
      }
    );
    answeredAfterSave.current = saving;
    void saving.finally(() => {
      if (answeredAfterSave.current === saving) answeredAfterSave.current = null;
    });
  }

  // Saves an edit no save holds yet, such as one a failed save left, then waits for the save.
  async function discuss() {
    field.commit();
    if (await (answeredAfterSave.current ?? true)) onDiscuss();
  }

  const field = useCommitOnBlur({ saved: savedAnswer, onCommit: save, submitOnEnter: false });

  return (
    <Box sx={{ pt: 1 }}>
      <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1, mb: 1.5 }}>
        <Typography variant="body2" sx={{ fontWeight: 600, flex: 1 }}>
          {question}
        </Typography>
        {isAnswered(savedAnswer) && (
          <IconButtonWithTooltip
            label={t('structure.chapterDetail.questions.discuss')}
            onClick={() => void discuss()}
            icon={<DiscussionIcon sx={{ fontSize: ICON_SIZE.ui }} />}
            size="small"
            edge="end"
            sx={{ my: -0.75 }}
          />
        )}
      </Box>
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
  onDiscussQuestion: (questionId: number) => void;
}

export const ChapterQuestionsSection = ({
  chapterId,
  bookId,
  digestSummary,
  onDiscussQuestion,
}: ChapterQuestionsSectionProps) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const mutationErrorHandler = useMutationErrorHandler();

  const queryKey = getGetBookDigestsQueryKey(bookId);

  const { mutateAsync: saveAnswers } = useUpdateDigestAnswers({
    mutation: {
      onError: mutationErrorHandler(t('structure.chapterDetail.questions.errors.saveAnswer')),
      onSuccess: (updatedChapter, { chapterId: answeredChapterId, data }) => {
        if (data.answers.some(({ user_answer }) => isAnswered(user_answer))) {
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

  // The endpoint patches by question id, so one field's save leaves the
  // other answers as they are.
  const handleAnswerSave = (questionId: number, answer: string) =>
    saveAnswers({
      chapterId,
      data: { answers: [{ question_id: questionId, user_answer: answer }] },
    });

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
            {digestSummary.questions.map((q) => (
              <DigestAnswerField
                // Keyed by question id, so navigating chapters starts the fields
                // fresh rather than carrying one chapter's text over.
                key={q.id}
                question={q.question}
                savedAnswer={q.user_answer}
                onSave={(answer) => handleAnswerSave(q.id, answer)}
                onDiscuss={() => onDiscussQuestion(q.id)}
              />
            ))}
          </Stack>
        )}
      </AIFeature>
    </>
  );
};
