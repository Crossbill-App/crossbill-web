import { SelectedIcon, SortIcon } from '@/theme/Icons.tsx';
import { Button, Divider, ListItemIcon, Menu, MenuItem } from '@mui/material';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  BOOK_SORTS,
  orderLabel,
  SORT_ORDERS,
  sortLabel,
  type SortProps,
} from './libraryListOptions.ts';

interface ChoiceItemProps {
  label: string;
  selected: boolean;
  onSelect: () => void;
}

const choiceItem = ({ label, selected, onSelect }: ChoiceItemProps) => (
  <MenuItem
    key={label}
    role="menuitemradio"
    aria-checked={selected}
    selected={selected}
    onClick={onSelect}
  >
    <ListItemIcon>{selected && <SelectedIcon fontSize="small" />}</ListItemIcon>
    {label}
  </MenuItem>
);

/** A button naming the library's current order, opening a menu that changes it. */
export const SortMenu = ({ sort, order, onSortChange, onOrderChange }: SortProps) => {
  const { t } = useTranslation();
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);

  return (
    <>
      <Button
        aria-haspopup="menu"
        aria-expanded={Boolean(anchorEl)}
        aria-label={t('library.listControls.sortButton', {
          field: sortLabel(sort),
          direction: orderLabel(sort, order),
        })}
        onClick={(event) => setAnchorEl(event.currentTarget)}
        startIcon={<SortIcon />}
        sx={{ flexShrink: 0, whiteSpace: 'nowrap', px: 1.5 }}
      >
        {t('library.listControls.sortButtonText', {
          field: sortLabel(sort),
          direction: orderLabel(sort, order),
        })}
      </Button>
      <Menu anchorEl={anchorEl} open={Boolean(anchorEl)} onClose={() => setAnchorEl(null)}>
        {BOOK_SORTS.map((option) =>
          choiceItem({
            label: sortLabel(option),
            selected: option === sort,
            onSelect: () => {
              setAnchorEl(null);
              onSortChange(option);
            },
          })
        )}
        <Divider />
        {SORT_ORDERS.map((option) =>
          choiceItem({
            label: orderLabel(sort, option),
            selected: option === order,
            onSelect: () => {
              setAnchorEl(null);
              onOrderChange(option);
            },
          })
        )}
      </Menu>
    </>
  );
};
