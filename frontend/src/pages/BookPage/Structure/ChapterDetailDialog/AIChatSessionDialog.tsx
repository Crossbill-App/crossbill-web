import { useSendAiChatSessionMessage } from '@/api/generated/ai-chat-sessions/ai-chat-sessions';
import type { ChapterWithHighlights } from '@/api/generated/model';
import { Box, Chip } from '@mui/material';
import { useMutation } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';

import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { CommonDialogTitle } from '@/components/dialogs/CommonDialogTitle.tsx';
import { FormErrorAlert } from '@/components/FormErrorAlert.tsx';
import { useRecordAnalyticsEventOnShow } from '@/lib/analytics.ts';

import { AIChatMessageInput } from './aiChatSession/AIChatMessageInput.tsx';
import { type AIChatMessage, AIChatMessageList } from './aiChatSession/AIChatMessageList.tsx';
import { AIChatSessionError } from './aiChatSession/AIChatSessionError.tsx';
import { AnsweredQuestionBubble } from './aiChatSession/AnsweredQuestionBubble.tsx';
import type { AIChatSessionVariant, StartedAIChatSession } from './aiChatSessionVariants.ts';

interface AIChatSessionDialogProps<Target> {
  target: Target | null;
  onClose: () => void;
  bookId: number;
  chapter: ChapterWithHighlights;
  variant: AIChatSessionVariant<Target>;
  onSaveNote?: (content: string) => void;
}

/** Wrapper that remounts inner content each time the dialog opens, giving fresh state. */
export const AIChatSessionDialog = <Target,>({
  target,
  onClose,
  bookId,
  chapter,
  variant,
  onSaveNote,
}: AIChatSessionDialogProps<Target>) => {
  useRecordAnalyticsEventOnShow(
    target !== null
      ? {
          name: 'ai_chat_session_opened',
          book_id: bookId,
          chapter_id: chapter.id,
          kind: variant.kind,
        }
      : null
  );
  const [footer, setFooter] = useState<HTMLElement | null>(null);
  const title = <CommonDialogTitle>{variant.title(chapter.name)}</CommonDialogTitle>;

  return (
    <CommonDialog
      open={target !== null}
      onClose={onClose}
      maxWidth="md"
      title={title}
      footerActions={<Box ref={setFooter} sx={{ flex: 1, pt: 1 }} />}
    >
      {target !== null && (
        <AIChatSessionContent
          target={target}
          bookId={bookId}
          chapter={chapter}
          variant={variant}
          onSaveNote={onSaveNote}
          footer={footer}
        />
      )}
    </CommonDialog>
  );
};

interface AIChatSessionContentProps<Target> {
  target: Target;
  bookId: number;
  chapter: ChapterWithHighlights;
  variant: AIChatSessionVariant<Target>;
  onSaveNote?: (content: string) => void;
  /**
   * Where the input goes, below the error of a message that failed to send: outside the
   * content, which scrolls and animates its height.
   */
  footer: HTMLElement | null;
}

const AIChatSessionContent = <Target,>({
  target,
  bookId,
  chapter,
  variant,
  onSaveNote,
  footer,
}: AIChatSessionContentProps<Target>) => {
  const { t } = useTranslation();
  const [messages, setMessages] = useState<AIChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [aiChatSession, setAIChatSession] = useState<StartedAIChatSession | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { mutate: startAIChatSession, isPending: isCreating } = useMutation({
    mutationFn: () => variant.start(target),
    onSuccess: (started) => {
      setError(null);
      setAIChatSession(started);
      setMessages(
        started.message
          ? [
              {
                role: 'assistant',
                content: started.message,
                sources: [],
                flashcardSuggestions: [],
                noteSuggestions: [],
              },
            ]
          : []
      );
    },
    onError: () => {
      setError(t('structure.chapterDetail.aiChatSession.error'));
    },
  });

  const { mutate: sendMessage, isPending: isSending } = useSendAiChatSessionMessage({
    mutation: {
      onSuccess: (data) => {
        setError(null);
        setMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            content: data.message,
            sources: data.sources,
            flashcardSuggestions: data.flashcard_suggestions,
            noteSuggestions: data.note_suggestions,
          },
        ]);
      },
      onError: () => {
        setMessages((prev) => (prev[prev.length - 1]?.role === 'user' ? prev.slice(0, -1) : prev));
        setError(t('structure.chapterDetail.aiChatSession.error'));
      },
    },
  });

  // StrictMode runs mount effects twice in development; the ref keeps one start per open.
  const hasStarted = useRef(false);
  useEffect(() => {
    if (hasStarted.current) return;
    hasStarted.current = true;
    startAIChatSession();
  }, [startAIChatSession]);

  const send = useCallback(
    (userMessage: string, onFailure?: () => void) => {
      if (!aiChatSession || isSending) return false;

      setError(null);
      setMessages((prev) => [...prev, { role: 'user', content: userMessage }]);
      sendMessage(
        { aiChatSessionId: aiChatSession.aiChatSessionId, data: { message: userMessage } },
        { onError: onFailure }
      );
      return true;
    },
    [aiChatSession, isSending, sendMessage]
  );

  // The input takes text while a message sends, so one that fails goes back before that text.
  const handleSend = useCallback(() => {
    const userMessage = input.trim();
    const putBack = () =>
      setInput((typedSince) => (typedSince.trim() ? `${userMessage}\n${typedSince}` : userMessage));
    if (userMessage && send(userMessage, putBack)) setInput('');
  }, [input, send]);

  const handleRetryCreate = useCallback(() => {
    setError(null);
    startAIChatSession();
  }, [startAIChatSession]);

  const hasAIChatSessionError = !!(error && !aiChatSession);
  const { suggestedMessage } = variant;
  const showsSuggestedMessage =
    suggestedMessage && aiChatSession && !messages.some((message) => message.role === 'user');

  return (
    <>
      <AIChatSessionError
        error={hasAIChatSessionError ? error : null}
        isCreating={isCreating}
        onRetry={handleRetryCreate}
      />
      <AIChatMessageList
        bookId={bookId}
        chapter={chapter}
        messages={messages}
        onSaveNote={onSaveNote}
        lead={
          aiChatSession?.answeredQuestion && (
            <AnsweredQuestionBubble {...aiChatSession.answeredQuestion} />
          )
        }
      />
      {showsSuggestedMessage && (
        <Box sx={{ display: 'flex', justifyContent: 'flex-end', mb: 2 }}>
          <Chip
            variant="filled"
            color="primary"
            label={suggestedMessage.label()}
            onClick={() => send(suggestedMessage.message())}
          />
        </Box>
      )}
      {footer &&
        createPortal(
          <>
            {aiChatSession && <FormErrorAlert message={error ?? undefined} />}
            <AIChatMessageInput
              value={input}
              placeholder={variant.inputPlaceholder()}
              onChange={setInput}
              onSend={handleSend}
              disabled={isCreating || hasAIChatSessionError}
              sendDisabled={!input.trim() || isSending || isCreating}
            />
          </>,
          footer
        )}
    </>
  );
};
