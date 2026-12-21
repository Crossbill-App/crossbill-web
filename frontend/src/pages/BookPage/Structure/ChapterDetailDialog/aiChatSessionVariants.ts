import {
  useCreateDiscussionSession,
  useCreateQuizSession,
} from '@/api/generated/ai-chat-sessions/ai-chat-sessions';
import type { AIChatSessionKind } from '@/api/generated/model';
import { i18n } from '@/i18n';

/**
 * A variant selects which endpoint starts the {@link AIChatSessionDialog}'s AI Chat Session.
 * A quiz and a discussion share the same request/response shapes and UI, and one endpoint
 * sends the messages of every kind.
 */
export interface AIChatSessionVariant {
  kind: AIChatSessionKind;
  title: (chapterName: string) => string;
  /** What the input asks for. The two variants ask for different things. */
  inputPlaceholder: () => string;
  useCreateAIChatSession: typeof useCreateDiscussionSession;
}

export const DISCUSSION_VARIANT: AIChatSessionVariant = {
  kind: 'discussion',
  title: (chapterName) =>
    i18n.t('structure.chapterDetail.aiChatSession.discussionTitle', { chapterName }),
  inputPlaceholder: () => i18n.t('structure.chapterDetail.aiChatSession.discussionPlaceholder'),
  useCreateAIChatSession: useCreateDiscussionSession,
};

export const QUIZ_VARIANT: AIChatSessionVariant = {
  kind: 'quiz',
  title: (chapterName) =>
    i18n.t('structure.chapterDetail.aiChatSession.quizTitle', { chapterName }),
  inputPlaceholder: () => i18n.t('structure.chapterDetail.aiChatSession.quizPlaceholder'),
  useCreateAIChatSession: useCreateQuizSession,
};
