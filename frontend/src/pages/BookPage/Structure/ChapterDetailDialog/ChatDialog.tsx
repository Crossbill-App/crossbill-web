import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { CommonDialogTitle } from '@/components/dialogs/CommonDialogTitle.tsx';

import { AiChatSessionError } from './chat/AiChatSessionError.tsx';
import { ChatInput } from './chat/ChatInput.tsx';
import { type ChatMessage, ChatMessageList } from './chat/ChatMessageList.tsx';
import type { ChatVariant } from './chatVariants.ts';

interface ChatDialogProps {
  open: boolean;
  onClose: () => void;
  chapterId: number;
  chapterName: string;
  variant: ChatVariant;
  onSaveNote?: (content: string) => void;
}

/** Wrapper that remounts inner content each time the dialog opens, giving fresh state. */
export const ChatDialog = ({
  open,
  onClose,
  chapterId,
  chapterName,
  variant,
  onSaveNote,
}: ChatDialogProps) => {
  const title = <CommonDialogTitle>{variant.title(chapterName)}</CommonDialogTitle>;

  return (
    <CommonDialog open={open} onClose={onClose} maxWidth="md" title={title}>
      {open && <ChatContent chapterId={chapterId} variant={variant} onSaveNote={onSaveNote} />}
    </CommonDialog>
  );
};

interface ChatContentProps {
  chapterId: number;
  variant: ChatVariant;
  onSaveNote?: (content: string) => void;
}

const ChatContent = ({ chapterId, variant, onSaveNote }: ChatContentProps) => {
  const { t } = useTranslation();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [aiChatSessionId, setAiChatSessionId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { mutate: createAiChatSession, isPending: isCreating } = variant.useCreateAiChatSession({
    mutation: {
      onSuccess: (data) => {
        setError(null);
        setAiChatSessionId(data.ai_chat_session_id);
        setMessages([{ role: 'assistant', content: data.message }]);
      },
      onError: () => {
        setError(t('structure.chapterDetail.chat.error'));
      },
    },
  });

  const { mutate: sendMessage, isPending: isSending } = variant.useSendMessage({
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
        setError(t('structure.chapterDetail.chat.error'));
      },
    },
  });

  // Start the AI chat session on mount
  useEffect(() => {
    createAiChatSession({ chapterId });
  }, [createAiChatSession, chapterId]);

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
    createAiChatSession({ chapterId });
  }, [createAiChatSession, chapterId]);

  const hasAiChatSessionError = !!(error && !aiChatSessionId);

  return (
    <>
      <AiChatSessionError
        error={error}
        hasAiChatSession={aiChatSessionId !== null}
        isCreating={isCreating}
        onRetry={handleRetryCreate}
      />
      <ChatMessageList
        messages={messages}
        isLoading={isSending}
        error={error}
        onSaveNote={onSaveNote}
      />
      <ChatInput
        value={input}
        placeholder={variant.inputPlaceholder()}
        onChange={setInput}
        onSend={handleSend}
        disabled={isSending || isCreating || hasAiChatSessionError}
        sendDisabled={!input.trim() || isSending || isCreating}
      />
    </>
  );
};
