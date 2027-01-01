import { Box, CircularProgress, Typography } from '@mui/material';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

const LONG_WAIT_MS = 5_000;

export const AwaitingReply = () => {
  const { t } = useTranslation();
  const [isLongWait, setIsLongWait] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setIsLongWait(true), LONG_WAIT_MS);
    return () => clearTimeout(timer);
  }, []);

  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
      <CircularProgress size={24} sx={{ flexShrink: 0 }} />
      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
        {isLongWait
          ? t('structure.chapterDetail.aiChatSession.awaitingReply.longWait')
          : t('structure.chapterDetail.aiChatSession.awaitingReply.thinking')}
      </Typography>
    </Box>
  );
};
