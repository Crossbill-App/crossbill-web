import { ChoiceSection } from '@/components/inputs/ChoiceSection.tsx';
import { BottomDrawer } from '@/components/layout/BottomDrawer.tsx';
import { FilterListIcon } from '@/theme/Icons.tsx';
import { Badge, Box, IconButton } from '@mui/material';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  BOOK_SORTS,
  orderLabel,
  SORT_ORDERS,
  sortLabels,
  type SortProps,
  type StageFilterProps,
} from './libraryListOptions.ts';
import { StageFilterChips } from './StageFilterChips.tsx';

/** Every list control behind one button, for a screen with no room to lay them out. */
export const FilterAndSortDrawer = ({
  stages,
  onStageToggle,
  sort,
  order,
  onSortChange,
  onOrderChange,
}: StageFilterProps & SortProps) => {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);

  return (
    <>
      <IconButton
        aria-label={t('library.listControls.filterAndSort')}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen(true)}
      >
        <Badge badgeContent={stages.length} color="primary">
          <FilterListIcon />
        </Badge>
      </IconButton>
      <BottomDrawer open={open} onClose={() => setOpen(false)}>
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
          <StageFilterChips stages={stages} onStageToggle={onStageToggle} />
          <ChoiceSection
            heading={t('library.listControls.sortBy')}
            options={BOOK_SORTS}
            labels={sortLabels()}
            value={sort}
            onSelect={onSortChange}
          />
          <ChoiceSection
            heading={t('library.listControls.direction')}
            options={SORT_ORDERS}
            labels={{ asc: orderLabel(sort, 'asc'), desc: orderLabel(sort, 'desc') }}
            value={order}
            onSelect={onOrderChange}
          />
        </Box>
      </BottomDrawer>
    </>
  );
};
