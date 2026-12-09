import { useGetBookHighlightLabelsSuspense } from '@/api/generated/highlight-labels/highlight-labels.ts';
import type { HighlightLabelInBook } from '@/api/generated/model';
import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { ColorDot } from '@/components/highlights/ColorDot.tsx';
import { useHighlightLabelSave } from '@/components/highlights/useHighlightLabelSave.ts';
import { SavedIndicator } from '@/components/SavedIndicator.tsx';
import { useSaveStatus } from '@/hooks/useSaveStatus.ts';
import { deviceColorName, isLabelableColor } from '@/utils/colorUtils.ts';
import { Box, Button, Divider, Stack, TextField, Typography } from '@mui/material';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

interface LabelRowProps {
  bookId: number;
  label: HighlightLabelInBook;
}

const LabelRow = ({ bookId, label }: LabelRowProps) => {
  const { t } = useTranslation();
  const [name, setName] = useState(label.label || '');
  const saveStatus = useSaveStatus();
  const edits = useHighlightLabelSave(bookId, saveStatus);

  const { color } = label;
  const colour = deviceColorName(color);
  // A colour the e-reader sent that is not one of KOReader's nine takes no label.
  const labelable = isLabelableColor(color);
  const inherited = labelable && !label.label && !name.trim() ? label.global_label : null;
  const inheritedHint = inherited ? t('book.navigation.labelsDialog.inherited') : undefined;

  const submitName = () => {
    if (edits.isSaving || !labelable) return;
    const trimmed = name.trim();
    if (trimmed !== (label.label || '')) edits.save(color, trimmed);
  };

  return (
    <Box>
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center', mb: 1 }}>
        <ColorDot color={label.display_color} />
        <Typography variant="subtitle2" sx={{ fontWeight: 600 }}>
          {colour}
        </Typography>
        <Typography variant="caption" sx={{ color: 'text.secondary' }}>
          {t('common.counts.highlights', { count: label.highlight_count })}
        </Typography>
      </Stack>
      <TextField
        value={name}
        onChange={(event) => setName(event.target.value)}
        onBlur={submitName}
        onKeyDown={(event) => {
          if (event.key === 'Enter') {
            event.preventDefault();
            submitName();
          }
        }}
        disabled={!labelable}
        placeholder={labelable ? inherited || t('common.placeholders.labelName') : undefined}
        helperText={labelable ? inheritedHint : t('book.navigation.labelsDialog.notLabelable')}
        // Named per row: several of these fields sit in one dialog, and
        // "Label name..." alone would leave them indistinguishable.
        slotProps={{
          // The one explanation of a dead field should not be the faintest text in the dialog.
          formHelperText: { sx: { '&.Mui-disabled': { color: 'text.secondary' } } },
          htmlInput: { 'aria-label': t('book.navigation.labelsDialog.nameFor', { colour }) },
        }}
        size="small"
        fullWidth
      />
      <SavedIndicator status={saveStatus.status} sx={{ mt: 1 }} />
    </Box>
  );
};

const LabelRows = ({ bookId }: { bookId: number }) => {
  const { data } = useGetBookHighlightLabelsSuspense(bookId);

  return (
    <Stack divider={<Divider />} spacing={3} sx={{ mt: 3 }}>
      {data.items.map((label) => (
        <LabelRow key={label.color} bookId={bookId} label={label} />
      ))}
    </Stack>
  );
};

interface HighlightLabelsDialogProps {
  bookId: number;
  open: boolean;
  onClose: () => void;
}

/** The colours the book's highlights are drawn in, each with the name the book gives it. */
export const HighlightLabelsDialog = ({ bookId, open, onClose }: HighlightLabelsDialogProps) => {
  const { t } = useTranslation();

  return (
    <CommonDialog
      open={open}
      onClose={onClose}
      title={t('book.navigation.labelsDialog.title')}
      maxWidth="xs"
      footerActions={
        <Box sx={{ display: 'flex', width: '100%', justifyContent: 'flex-end' }}>
          <Button onClick={onClose}>{t('common.actions.done')}</Button>
        </Box>
      }
    >
      <LabelRows bookId={bookId} />
    </CommonDialog>
  );
};
