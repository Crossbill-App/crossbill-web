import { SectionTitle } from '@/components/typography/SectionTitle.tsx';
import { Box, Chip } from '@mui/material';
import { useTranslation } from 'react-i18next';
import { STAGE_FILTERS, stageFilterLabel, type StageFilterProps } from './libraryListOptions.ts';

/** A headed group of toggle chips that narrow the library to the chosen reading stages. */
export const StageFilterChips = ({ stages, onStageToggle }: StageFilterProps) => {
  const { t } = useTranslation();

  return (
    <Box>
      <SectionTitle>{t('library.listControls.stage')}</SectionTitle>
      <Box
        role="group"
        aria-label={t('library.listControls.stage')}
        sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}
      >
        {STAGE_FILTERS.map((stage) => {
          const active = stages.includes(stage);
          return (
            <Chip
              key={stage}
              size="medium"
              label={stageFilterLabel(stage)}
              color={active ? 'primary' : 'default'}
              variant={active ? 'filled' : 'outlined'}
              aria-pressed={active}
              onClick={() => onStageToggle(stage)}
            />
          );
        })}
      </Box>
    </Box>
  );
};
