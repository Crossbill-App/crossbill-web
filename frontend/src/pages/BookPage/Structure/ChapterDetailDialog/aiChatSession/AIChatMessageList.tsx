import type {
  AIChatSessionFlashcardSuggestionItem,
  AIChatSessionNoteSuggestionItem,
  ChapterWithHighlights,
} from '@/api/generated/model';
import { Box, Typography, useTheme } from '@mui/material';
import { type ReactNode, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { NoteAddIcon } from '@/theme/Icons.tsx';

import { AwaitingReply } from './AwaitingReply.tsx';
import { type CitedSource, withoutCitations } from './citations.ts';
import { CitedReply } from './CitedReply.tsx';
import { ReplyFlashcardSuggestions } from './ReplyFlashcardSuggestions.tsx';
import { ReplyNoteSuggestions } from './ReplyNoteSuggestions.tsx';
import { useRevealNewest } from './useRevealNewest.ts';

interface UserMessage {
  role: 'user';
  content: string;
}

interface AssistantMessage {
  role: 'assistant';
  content: string;
  sources: CitedSource[];
  flashcardSuggestions: AIChatSessionFlashcardSuggestionItem[];
  noteSuggestions: AIChatSessionNoteSuggestionItem[];
}

export type AIChatMessage = UserMessage | AssistantMessage;

interface AIChatMessageListProps {
  bookId: number;
  chapter: ChapterWithHighlights;
  messages: AIChatMessage[];
  onSaveNote?: (content: string) => void;
  /** Shown above the messages, as the conversation's first entry. */
  lead?: ReactNode;
}

export const UserBubble = ({ children }: { children: ReactNode }) => (
  <Box
    sx={{
      alignSelf: 'flex-end',
      maxWidth: '80%',
      p: 1.5,
      borderRadius: 2,
      bgcolor: 'primary.main',
      color: 'primary.contrastText',
    }}
  >
    {children}
  </Box>
);

export const AIChatMessageList = ({
  bookId,
  chapter,
  messages,
  onSaveNote,
  lead,
}: AIChatMessageListProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const listRef = useRef<HTMLDivElement>(null);
  useRevealNewest(listRef, messages.length);
  const isAwaitingReply = messages[messages.length - 1]?.role === 'user';

  const focusList = () => listRef.current?.focus({ preventScroll: true });

  return (
    <Box
      ref={listRef}
      tabIndex={-1}
      sx={{
        display: 'flex',
        flexDirection: 'column',
        gap: 2,
        mt: 2,
        mb: 2,
        outline: 'none',
      }}
    >
      {lead}
      {messages.map((msg, i) =>
        msg.role === 'user' ? (
          <UserBubble key={i}>
            <Typography variant="body1">{msg.content}</Typography>
          </UserBubble>
        ) : (
          <Box key={i} sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            {msg.content.trim() && (
              <Box
                sx={{
                  alignSelf: 'flex-start',
                  maxWidth: '80%',
                  p: 1.5,
                  borderRadius: 2,
                  bgcolor: theme.customColors.backgrounds.subtle,
                }}
              >
                <CitedReply text={msg.content} sources={msg.sources} bookId={bookId} />
                {onSaveNote && (
                  <Box sx={{ display: 'flex', justifyContent: 'flex-end', mt: 0.5 }}>
                    <IconButtonWithTooltip
                      label={t('structure.chapterDetail.aiChatSession.saveAsNote')}
                      onClick={() => onSaveNote(withoutCitations(msg.content, msg.sources))}
                      icon={<NoteAddIcon fontSize="small" />}
                    />
                  </Box>
                )}
              </Box>
            )}
            {msg.flashcardSuggestions.length > 0 && (
              <ReplyFlashcardSuggestions
                bookId={bookId}
                chapter={chapter}
                suggested={msg.flashcardSuggestions}
                onEmptied={focusList}
              />
            )}
            {msg.noteSuggestions.length > 0 && (
              <ReplyNoteSuggestions
                chapter={chapter}
                suggested={msg.noteSuggestions}
                onEmptied={focusList}
              />
            )}
          </Box>
        )
      )}

      {/* Always mounted, because a live region that appears together with its text announces
          nothing. Empty, it takes back the gap above it. */}
      <Box role="status" sx={{ alignSelf: 'flex-start', '&:empty': { mt: -2 } }}>
        {isAwaitingReply && <AwaitingReply />}
      </Box>
    </Box>
  );
};
