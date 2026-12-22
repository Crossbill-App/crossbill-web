import type { CreateAIChatSessionResponse, SendChatMessageResponse } from '@/api/generated/model';
import { http, HttpResponse } from 'msw';

const DISCUSSION_OPENER = 'What do you want to discuss?';

/** A chapter's discussion, whose assistant answers message n with `replies[n]`. */
export const discussionApi = (replies: SendChatMessageResponse[]) => {
  const unsent = [...replies];
  return [
    http.post('/api/v1/chapters/:chapterId/discussion-sessions', () =>
      HttpResponse.json(
        { ai_chat_session_id: 7, message: DISCUSSION_OPENER } satisfies CreateAIChatSessionResponse,
        { status: 201 }
      )
    ),
    http.post('/api/v1/ai-chat-sessions/:aiChatSessionId/messages', () => {
      const reply = unsent.shift();
      return reply ? HttpResponse.json(reply) : new HttpResponse(null, { status: 500 });
    }),
  ];
};
