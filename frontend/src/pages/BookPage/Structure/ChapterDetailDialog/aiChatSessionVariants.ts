import {
  createDiscussionSession,
  createQuestionDiscussion,
  createQuizSession,
} from '@/api/generated/ai-chat-sessions/ai-chat-sessions';
import type { AIChatSessionKind, CreateAIChatSessionResponse } from '@/api/generated/model';
import { i18n } from '@/i18n';

interface ChapterTarget {
  chapterId: number;
}

export interface DigestQuestionTarget {
  questionId: number;
}

export interface AnsweredDigestQuestion {
  question: string;
  userAnswer: string;
}

export interface StartedAIChatSession {
  aiChatSessionId: number;
  /** The assistant's opening message; a question discussion shows none. */
  message?: string;
  /** The question a question discussion holds a snapshot of. */
  answeredQuestion?: AnsweredDigestQuestion;
}

interface SuggestedMessage {
  label: () => string;
  message: () => string;
}

/**
 * A variant is one kind of AI Chat Session in the {@link AIChatSessionDialog}: what it is
 * started on and how, and its copy. One endpoint sends the messages of every kind.
 */
export interface AIChatSessionVariant<Target> {
  kind: AIChatSessionKind;
  title: (chapterName: string) => string;
  inputPlaceholder: () => string;
  start: (target: Target) => Promise<StartedAIChatSession>;
  /** Offered until the user sends their first message. */
  suggestedMessage?: SuggestedMessage;
}

const started = ({
  ai_chat_session_id,
  message,
}: CreateAIChatSessionResponse): StartedAIChatSession => ({
  aiChatSessionId: ai_chat_session_id,
  message,
});

export const DISCUSSION_VARIANT: AIChatSessionVariant<ChapterTarget> = {
  kind: 'discussion',
  title: (chapterName) =>
    i18n.t('structure.chapterDetail.aiChatSession.discussionTitle', { chapterName }),
  inputPlaceholder: () => i18n.t('structure.chapterDetail.aiChatSession.discussionPlaceholder'),
  start: ({ chapterId }) => createDiscussionSession(chapterId).then(started),
};

export const QUIZ_VARIANT: AIChatSessionVariant<ChapterTarget> = {
  kind: 'quiz',
  title: (chapterName) =>
    i18n.t('structure.chapterDetail.aiChatSession.quizTitle', { chapterName }),
  inputPlaceholder: () => i18n.t('structure.chapterDetail.aiChatSession.quizPlaceholder'),
  start: ({ chapterId }) => createQuizSession(chapterId).then(started),
};

export const QUESTION_DISCUSSION_VARIANT: AIChatSessionVariant<DigestQuestionTarget> = {
  kind: 'question_discussion',
  title: (chapterName) =>
    i18n.t('structure.chapterDetail.aiChatSession.questionDiscussionTitle', { chapterName }),
  inputPlaceholder: () =>
    i18n.t('structure.chapterDetail.aiChatSession.questionDiscussionPlaceholder'),
  start: async ({ questionId }) => {
    const response = await createQuestionDiscussion(questionId);
    return {
      aiChatSessionId: response.ai_chat_session_id,
      answeredQuestion: { question: response.question, userAnswer: response.user_answer },
    };
  },
  suggestedMessage: {
    label: () => i18n.t('structure.chapterDetail.aiChatSession.assessAnswer.label'),
    message: () => i18n.t('structure.chapterDetail.aiChatSession.assessAnswer.message'),
  },
};
