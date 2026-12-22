import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { SendIcon } from '@/theme/Icons.tsx';
import { InputAdornment, TextField } from '@mui/material';
import { useCallback, useRef } from 'react';
import { useTranslation } from 'react-i18next';

interface AIChatMessageInputProps {
  value: string;
  placeholder: string;
  onChange: (value: string) => void;
  onSend: () => void;
  disabled: boolean;
  sendDisabled: boolean;
}

export const AIChatMessageInput = ({
  value,
  placeholder,
  onChange,
  onSend,
  disabled,
  sendDisabled,
}: AIChatMessageInputProps) => {
  const { t } = useTranslation();
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        onSend();
      }
    },
    [onSend]
  );

  // Sending disables the button, which would drop the focus the click gave it.
  const handleSendClick = () => {
    onSend();
    inputRef.current?.focus();
  };

  return (
    <TextField
      inputRef={inputRef}
      fullWidth
      placeholder={placeholder}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      onKeyDown={handleKeyDown}
      disabled={disabled}
      multiline
      maxRows={3}
      sx={{ '& .MuiOutlinedInput-root': { bgcolor: 'background.default' } }}
      slotProps={{
        input: {
          endAdornment: (
            <InputAdornment position="end">
              <IconButtonWithTooltip
                label={t('structure.chapterDetail.aiChatSession.sendMessage')}
                onClick={handleSendClick}
                disabled={sendDisabled}
                color="primary"
                icon={<SendIcon />}
              />
            </InputAdornment>
          ),
        },
      }}
    />
  );
};
