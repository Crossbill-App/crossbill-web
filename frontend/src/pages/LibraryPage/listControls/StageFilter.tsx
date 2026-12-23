import { DropdownIcon, FilterListIcon } from '@/theme/Icons.tsx';
import { Box, Button, Chip, Popover } from '@mui/material';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { stageFilterLabel, type StageFilterProps } from './libraryListOptions.ts';
import { StageFilterChips } from './StageFilterChips.tsx';

/** A button that opens the reading stages to filter by, then the chosen ones, each removable. */
export const StageFilter = ({ stages, onStageToggle }: StageFilterProps) => {
  const { t } = useTranslation();
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);

  return (
    <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
      <Button
        variant="outlined"
        aria-haspopup="dialog"
        aria-expanded={Boolean(anchorEl)}
        startIcon={<FilterListIcon />}
        endIcon={<DropdownIcon />}
        onClick={(event) => setAnchorEl(event.currentTarget)}
      >
        {t('library.listControls.stageButton')}
      </Button>
      {stages.map((stage) => (
        <Chip
          key={stage}
          size="medium"
          label={stageFilterLabel(stage)}
          onDelete={() => onStageToggle(stage)}
        />
      ))}
      <Popover
        open={Boolean(anchorEl)}
        anchorEl={anchorEl}
        onClose={() => setAnchorEl(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
      >
        <Box sx={{ p: 3, maxWidth: 440 }}>
          <StageFilterChips stages={stages} onStageToggle={onStageToggle} />
        </Box>
      </Popover>
    </Box>
  );
};
