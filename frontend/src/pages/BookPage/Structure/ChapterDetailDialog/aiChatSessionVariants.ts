import {
  useCreateDiscussionSession,
  useCreateQuizSession,
  useSendDiscussionMessage,
  useSendQuizMessage,
} from '@/api/generated/ai-chat-sessions/ai-chat-sessions';
import type { AIChatSessionKind } from '@/api/generated/model';
import { i18n } from '@/i18n';

/**
 * A variant selects which backend endpoints back the {@link AIChatSessionDialog}. A quiz and
 * a discussion are both AI Chat Sessions, so they share the same request/response shapes
 * and UI. The `use*` hooks are structurally identical across variants.
 */
export interface AIChatSessionVariant {
  kind: AIChatSessionKind;
  title: (chapterName: string) => string;
  /** What the input asks for. The two variants ask for different things. */
  inputPlaceholder: () => string;
  useCreateAIChatSession: typeof useCreateDiscussionSession;
  useSendMessage: typeof useSendDiscussionMessage;
}

export const DISCUSSION_VARIANT: AIChatSessionVariant = {
  kind: 'discussion',
  title: (chapterName) =>
    i18n.t('structure.chapterDetail.aiChatSession.discussionTitle', { chapterName }),
  inputPlaceholder: () => i18n.t('structure.chapterDetail.aiChatSession.discussionPlaceholder'),
  useCreateAIChatSession: useCreateDiscussionSession,
  useSendMessage: useSendDiscussionMessage,
};

export const QUIZ_VARIANT: AIChatSessionVariant = {
  kind: 'quiz',
  title: (chapterName) =>
    i18n.t('structure.chapterDetail.aiChatSession.quizTitle', { chapterName }),
  inputPlaceholder: () => i18n.t('structure.chapterDetail.aiChatSession.quizPlaceholder'),
  useCreateAIChatSession: useCreateQuizSession,
  useSendMessage: useSendQuizMessage,
};
