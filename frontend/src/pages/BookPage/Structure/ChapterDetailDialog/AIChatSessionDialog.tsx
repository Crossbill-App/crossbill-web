import { useSendAiChatSessionMessage } from '@/api/generated/ai-chat-sessions/ai-chat-sessions';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { CommonDialogTitle } from '@/components/dialogs/CommonDialogTitle.tsx';
import { useRecordAnalyticsEventOnShow } from '@/lib/analytics.ts';

import { AIChatMessageInput } from './aiChatSession/AIChatMessageInput.tsx';
import { type AIChatMessage, AIChatMessageList } from './aiChatSession/AIChatMessageList.tsx';
import { AIChatSessionError } from './aiChatSession/AIChatSessionError.tsx';
import type { AIChatSessionVariant } from './aiChatSessionVariants.ts';

interface AIChatSessionDialogProps {
  open: boolean;
  onClose: () => void;
  bookId: number;
  chapterId: number;
  chapterName: string;
  variant: AIChatSessionVariant;
  onSaveNote?: (content: string) => void;
}

/** Wrapper that remounts inner content each time the dialog opens, giving fresh state. */
export const AIChatSessionDialog = ({
  open,
  onClose,
  bookId,
  chapterId,
  chapterName,
  variant,
  onSaveNote,
}: AIChatSessionDialogProps) => {
  useRecordAnalyticsEventOnShow(
    open
      ? {
          name: 'ai_chat_session_opened',
          book_id: bookId,
          chapter_id: chapterId,
          kind: variant.kind,
        }
      : null
  );
  const title = <CommonDialogTitle>{variant.title(chapterName)}</CommonDialogTitle>;

  return (
    <CommonDialog open={open} onClose={onClose} maxWidth="md" title={title}>
      {open && (
        <AIChatSessionContent chapterId={chapterId} variant={variant} onSaveNote={onSaveNote} />
      )}
    </CommonDialog>
  );
};

interface AIChatSessionContentProps {
  chapterId: number;
  variant: AIChatSessionVariant;
  onSaveNote?: (content: string) => void;
}

const AIChatSessionContent = ({ chapterId, variant, onSaveNote }: AIChatSessionContentProps) => {
  const { t } = useTranslation();
  const [messages, setMessages] = useState<AIChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [aiChatSessionId, setAIChatSessionId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { mutate: createAIChatSession, isPending: isCreating } = variant.useCreateAIChatSession({
    mutation: {
      onSuccess: (data) => {
        setError(null);
        setAIChatSessionId(data.ai_chat_session_id);
        setMessages([{ role: 'assistant', content: data.message }]);
      },
      onError: () => {
        setError(t('structure.chapterDetail.aiChatSession.error'));
      },
    },
  });

  const { mutate: sendMessage, isPending: isSending } = useSendAiChatSessionMessage({
    mutation: {
      onSuccess: (data) => {
        setError(null);
        setMessages((prev) => [...prev, { role: 'assistant', content: data.message }]);
      },
      onError: () => {
        // Remove the optimistically-added user message and restore it to input
        setMessages((prev) => {
          const last = prev[prev.length - 1];
          if (last.role === 'user') {
            setInput(last.content);
            return prev.slice(0, -1);
          }
          return prev;
        });
        setError(t('structure.chapterDetail.aiChatSession.error'));
      },
    },
  });

  useEffect(() => {
    createAIChatSession({ chapterId });
  }, [createAIChatSession, chapterId]);

  const handleSend = useCallback(() => {
    if (!input.trim() || !aiChatSessionId || isSending) return;

    setError(null);
    const userMessage = input.trim();
    setMessages((prev) => [...prev, { role: 'user', content: userMessage }]);
    setInput('');

    sendMessage({ aiChatSessionId, data: { message: userMessage } });
  }, [input, aiChatSessionId, isSending, sendMessage]);

  const handleRetryCreate = useCallback(() => {
    setError(null);
    createAIChatSession({ chapterId });
  }, [createAIChatSession, chapterId]);

  const hasAIChatSessionError = !!(error && !aiChatSessionId);

  return (
    <>
      <AIChatSessionError
        error={error}
        hasAIChatSession={aiChatSessionId !== null}
        isCreating={isCreating}
        onRetry={handleRetryCreate}
      />
      <AIChatMessageList
        messages={messages}
        isLoading={isSending}
        error={error}
        onSaveNote={onSaveNote}
      />
      <AIChatMessageInput
        value={input}
        placeholder={variant.inputPlaceholder()}
        onChange={setInput}
        onSend={handleSend}
        disabled={isSending || isCreating || hasAIChatSessionError}
        sendDisabled={!input.trim() || isSending || isCreating}
      />
    </>
  );
};
