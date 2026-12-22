import { Box, CircularProgress, Typography, useTheme } from '@mui/material';
import { type ReactNode, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';

import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { NoteAddIcon } from '@/theme/Icons.tsx';
import { markdownStyles } from '@/theme/theme';

export interface AIChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

interface AIChatMessageListProps {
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
  messages,
  isLoading,
  error,
  onSaveNote,
  lead,
}: AIChatMessageListProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, error]);

  return (
    <Box
      sx={{
        display: 'flex',
        flexDirection: 'column',
        gap: 2,
        mt: 2,
        mb: 2,
      }}
    >
      {lead}
      {messages.map((msg, i) =>
        msg.role === 'user' ? (
          <UserBubble key={i}>
            <Typography variant="body1">{msg.content}</Typography>
          </UserBubble>
        ) : (
          <Box
            key={i}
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
