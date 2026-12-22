import type { CreateAIChatSessionResponse, SendChatMessageResponse } from '@/api/generated/model';
import { http, HttpResponse } from 'msw';

const OPENERS = {
  discussion: 'What do you want to discuss?',
  quiz: '**Question 1/5:** What is a gate?',
};

/** A chapter's AI Chat Session, whose assistant answers message n with `replies[n]`. */
export const aiChatSessionApi = (
  kind: keyof typeof OPENERS,
  replies: SendChatMessageResponse[]
) => {
  const unsent = [...replies];
  return [
    http.post(`/api/v1/chapters/:chapterId/${kind}-sessions`, () =>
      HttpResponse.json(
        { ai_chat_session_id: 7, message: OPENERS[kind] } satisfies CreateAIChatSessionResponse,
        { status: 201 }
      )
    ),
    http.post('/api/v1/ai-chat-sessions/:aiChatSessionId/messages', () => {
      const reply = unsent.shift();
      return reply ? HttpResponse.json(reply) : new HttpResponse(null, { status: 500 });
    }),
  ];
};
