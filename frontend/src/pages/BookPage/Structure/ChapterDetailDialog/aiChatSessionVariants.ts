import {
  useCreateDiscussionSession,
  useCreateQuizSession,
  useSendDiscussionMessage,
  useSendQuizMessage,
} from '@/api/generated/ai-chat-sessions/ai-chat-sessions';
import { i18n } from '@/i18n';

/**
 * A chat variant selects which backend endpoints back the {@link ChatDialog}. A quiz and
 * a discussion are both AI chat sessions, so they share the same request/response shapes
 * and UI. The `use*` hooks are structurally identical across variants.
 */
export interface ChatVariant {
  title: (chapterName: string) => string;
  /** What the input asks for. The two variants ask for different things. */
  inputPlaceholder: () => string;
  useCreateAIChatSession: typeof useCreateDiscussionSession;
  useSendMessage: typeof useSendDiscussionMessage;
}

export const DISCUSSION_VARIANT: ChatVariant = {
  title: (chapterName) => i18n.t('structure.chapterDetail.chat.chatTitle', { chapterName }),
  inputPlaceholder: () => i18n.t('structure.chapterDetail.chat.chatPlaceholder'),
  useCreateAIChatSession: useCreateDiscussionSession,
  useSendMessage: useSendDiscussionMessage,
};

export const QUIZ_VARIANT: ChatVariant = {
  title: (chapterName) => i18n.t('structure.chapterDetail.chat.quizTitle', { chapterName }),
  inputPlaceholder: () => i18n.t('structure.chapterDetail.chat.quizPlaceholder'),
  useCreateAIChatSession: useCreateQuizSession,
  useSendMessage: useSendQuizMessage,
};
