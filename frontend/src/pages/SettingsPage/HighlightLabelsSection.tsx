import { useGetGlobalHighlightLabels } from '@/api/generated/highlight-labels/highlight-labels.ts';
import type { GlobalHighlightLabel } from '@/api/generated/model';
import { FormErrorAlert } from '@/components/FormErrorAlert.tsx';
import { ColorDot } from '@/components/highlights/ColorDot.tsx';
import { LabelNameField } from '@/components/highlights/LabelNameField.tsx';
import { useGlobalHighlightLabelSave } from '@/components/highlights/useHighlightLabelSave.ts';
import { SavedIndicator } from '@/components/SavedIndicator.tsx';
import { SectionTitle } from '@/components/typography/SectionTitle.tsx';
import { useSaveStatus } from '@/hooks/useSaveStatus.ts';
import { deviceColorName, isLabelableColor } from '@/utils/colorUtils.ts';
import { Box, Stack, Typography } from '@mui/material';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

/** One colour: its dot and name, the field for its global label, and the save marker. */
const GlobalLabelRow = ({ label }: { label: GlobalHighlightLabel }) => {
  const { t } = useTranslation();
  const stored = label.label ?? '';
  const [name, setName] = useState(stored);
  const saveStatus = useSaveStatus();
  const edits = useGlobalHighlightLabelSave(saveStatus);
  const colour = deviceColorName(label.color);

  const submitName = () => {
    const trimmed = name.trim();
    if (edits.isSaving || trimmed === stored || !isLabelableColor(label.color)) return;
    edits.save(label.color, trimmed);
  };

  return (
    <Box
      sx={{
        display: 'grid',
        gridTemplateColumns: '5.5rem 1fr 3.5rem',
        columnGap: 1.5,
        alignItems: 'center',
      }}
    >
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
        <ColorDot color={label.display_color} />
        <Typography variant="body2">{colour}</Typography>
      </Stack>
      <LabelNameField
        color={label.color}
        value={name}
        onChange={setName}
        onBlur={submitName}
        onEnter={submitName}
        ariaLabel={t('settings.highlightLabels.nameFor', { colour })}
      />
      <SavedIndicator status={saveStatus.status} />
    </Box>
  );
};

/**
 * The global label of each KOReader colour: what the colour is called in every
 * book that has not named it itself. A field saves when it is left or on
 * Enter, and an emptied field deletes the label.
 */
export const HighlightLabelsSection = () => {
  const { t } = useTranslation();
  const titleId = useId();
  const { data, isError } = useGetGlobalHighlightLabels();

  return (
    <Box component="section" aria-labelledby={titleId} sx={{ mt: 6 }}>
      <SectionTitle id={titleId} showDivider>
        {t('settings.highlightLabels.title')}
      </SectionTitle>
      <Typography variant="body2" sx={{ mb: 3, color: 'text.secondary' }}>
        {t('settings.highlightLabels.description')}
      </Typography>

      <FormErrorAlert message={isError ? t('settings.highlightLabels.loadFailed') : undefined} />

      <Stack spacing={1.5}>
        {data?.items.map((label) => (
          <GlobalLabelRow key={label.color} label={label} />
        ))}
      </Stack>
    </Box>
  );
};
