import type {
  AIChatSessionFlashcardSuggestionItem,
  AIChatSessionNoteSuggestionItem,
  ChapterWithHighlights,
} from '@/api/generated/model';
import { Box, CircularProgress, Typography, useTheme } from '@mui/material';
import { Fragment, type ReactNode, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';

import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { NoteAddIcon } from '@/theme/Icons.tsx';
import { markdownStyles } from '@/theme/theme';

import { ReplyFlashcardSuggestions } from './ReplyFlashcardSuggestions.tsx';
import { ReplyNoteSuggestions } from './ReplyNoteSuggestions.tsx';

interface UserMessage {
  role: 'user';
  content: string;
}

interface AssistantMessage {
  role: 'assistant';
  content: string;
  flashcardSuggestions: AIChatSessionFlashcardSuggestionItem[];
  noteSuggestions: AIChatSessionNoteSuggestionItem[];
}

export type AIChatMessage = UserMessage | AssistantMessage;

interface AIChatMessageListProps {
  bookId: number;
  chapter: ChapterWithHighlights;
  messages: AIChatMessage[];
  isLoading: boolean;
  error: string | null;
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
  isLoading,
  error,
  onSaveNote,
  lead,
}: AIChatMessageListProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const listRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, error]);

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
          <Fragment key={i}>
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
                <Box sx={markdownStyles(theme)}>
                  <ReactMarkdown>{msg.content}</ReactMarkdown>
                </Box>
                {onSaveNote && (
                  <Box sx={{ display: 'flex', justifyContent: 'flex-end', mt: 0.5 }}>
                    <IconButtonWithTooltip
                      label={t('structure.chapterDetail.aiChatSession.saveAsNote')}
                      onClick={() => onSaveNote(msg.content)}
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
          </Fragment>
        )
      )}

      {isLoading && (
        <Box sx={{ alignSelf: 'flex-start' }}>
          <CircularProgress size={24} />
        </Box>
      )}

      <div ref={messagesEndRef} />
    </Box>
  );
};
