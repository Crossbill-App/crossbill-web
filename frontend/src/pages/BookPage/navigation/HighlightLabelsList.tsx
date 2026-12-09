import { useGetBookHighlightLabels } from '@/api/generated/highlight-labels/highlight-labels.ts';
import type { HighlightLabelInBook } from '@/api/generated/model';
import { LabelChip } from '@/components/highlights/LabelChip.tsx';
import { EditIcon, PaletteIcon } from '@/theme/Icons.tsx';
import { deviceColorName } from '@/utils/colorUtils.ts';
import { Box, Button } from '@mui/material';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { HighlightLabelsDialog } from './HighlightLabelsDialog.tsx';
import { SidebarSectionHeader } from './SidebarSectionHeader.tsx';

interface HighlightLabelsListProps {
  bookId: number;
  selectedColor?: string | null;
  onLabelClick: (color: string | null) => void;
  hideTitle?: boolean;
}

const getLabelDisplayName = (label: HighlightLabelInBook): string =>
  label.label || label.global_label || deviceColorName(label.color);

export const HighlightLabelsList = ({
  bookId,
  selectedColor,
  onLabelClick,
  hideTitle,
}: HighlightLabelsListProps) => {
  const { t } = useTranslation();
  const { data } = useGetBookHighlightLabels(bookId);
  const [isEditing, setIsEditing] = useState(false);
  const labels = data?.items;

  // Shown from one label up. Hiding the section below two meant a reader whose
  // highlights are all one colour never learned labels can be named at all.
  if (!labels || labels.length === 0) {
    return null;
  }

  const editButton = (
    <Button size="small" startIcon={<EditIcon />} onClick={() => setIsEditing(true)}>
      {t('book.navigation.labels.editLabels')}
    </Button>
  );

  return (
    <Box>
      {hideTitle ? (
        <Box sx={{ display: 'flex', justifyContent: 'flex-end', mb: 1 }}>{editButton}</Box>
      ) : (
        <SidebarSectionHeader
          icon={PaletteIcon}
          title={t('book.navigation.labels.title')}
          action={editButton}
        />
      )}

      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
        {labels.map((label) => (
          <LabelChip
            key={label.color}
            name={getLabelDisplayName(label)}
            color={label.display_color}
            count={label.highlight_count}
            isSelected={selectedColor === label.color}
            onClick={() => onLabelClick(selectedColor === label.color ? null : label.color)}
          />
        ))}
      </Box>

      <HighlightLabelsDialog bookId={bookId} open={isEditing} onClose={() => setIsEditing(false)} />
    </Box>
  );
};
