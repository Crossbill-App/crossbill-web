import { useBodyScrollLock } from '@/hooks/useBodyScrollLock.ts';
import { CloseIcon } from '@/theme/Icons.tsx';
import { Box, Drawer, IconButton, type PaperProps } from '@mui/material';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

interface BottomDrawerProps {
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  paperProps?: Pick<PaperProps, 'role' | 'aria-label'>;
}

/** The sheet a phone gets in place of a sidebar or a popover, closed by its own button. */
export const BottomDrawer = ({ open, onClose, children, paperProps }: BottomDrawerProps) => {
  const { t } = useTranslation();

  useBodyScrollLock(open);

  return (
    <Drawer
      anchor="bottom"
      open={open}
      onClose={onClose}
      disableScrollLock
      // A dialog can open this sheet, and MUI puts drawers below dialogs.
      sx={{ zIndex: (theme) => theme.zIndex.modal }}
      slotProps={{ paper: paperProps }}
    >
      {/* Capped against the *dynamic* viewport, so the drawer stays clear of
          mobile browser chrome however much of it is showing. It scrolls its
          own content; `contain` keeps a pull that runs past either end from
          chaining out to the page behind it. */}
      <Box
        sx={{ p: 2, pb: 6, maxHeight: '80dvh', overflow: 'auto', overscrollBehavior: 'contain' }}
      >
        {/* Drag handle */}
        <Box sx={{ display: 'flex', justifyContent: 'center', mb: 1 }}>
          <Box
            sx={{
              width: 40,
              height: 4,
              borderRadius: 2,
              bgcolor: 'grey.300',
            }}
          />
        </Box>

        {/* Close button */}
        <Box sx={{ display: 'flex', justifyContent: 'flex-end', mb: 1 }}>
          <IconButton
            edge="end"
            onClick={onClose}
            aria-label={t('common.actions.close')}
            size="small"
          >
            <CloseIcon />
          </IconButton>
        </Box>

        {children}
      </Box>
    </Drawer>
  );
};
