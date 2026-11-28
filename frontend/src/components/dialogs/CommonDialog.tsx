import { AnimatedHeight } from '@/components/animations/AnimatedHeight.tsx';
import { DialogContentBoundary } from '@/components/dialogs/DialogContentBoundary.tsx';
import { useDialogStackEntry } from '@/components/dialogs/dialogStack.ts';
import type { DialogNavigation } from '@/components/dialogs/useDialogHorizontalNavigation.ts';
import { useBodyScrollLock } from '@/hooks/useBodyScrollLock.ts';
import { ArrowBackIcon, ArrowForwardIcon, CloseIcon } from '@/theme/Icons.tsx';
import { isTextEntry } from '@/utils/isTextEntry.ts';
import {
  Box,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  useMediaQuery,
  useTheme,
} from '@mui/material';
import { useEffect, type Key, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

interface CommonDialogProps {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  children: ReactNode;
  footerActions?: ReactNode;
  /**
   * Paging to the previous/next entity, bound to the left/right arrow keys and
   * rendered as one pair of controls, centred in the footer, at every width.
   */
  navigation?: DialogNavigation;
  maxWidth?: 'xs' | 'sm' | 'md' | 'lg' | 'xl';
  isLoading?: boolean;
  /** The next entity's content is loading behind the one still shown. */
  isPending?: boolean;
  /** The shown entity's identity; changing it clears a load error. */
  contentKey?: Key;
  /** Replaces the generic text shown when the content fails to load. */
  loadErrorMessage?: string;
  headerElement?: ReactNode;
}

const GUTTER = { xs: 3, sm: 5 };

interface NavArrowProps {
  direction: 'previous' | 'next';
  navigation: DialogNavigation;
  disabled?: boolean;
}

const NavArrow = ({ direction, navigation, disabled }: NavArrowProps) => {
  const { t } = useTranslation();
  const isPrevious = direction === 'previous';
  const enabled = isPrevious ? navigation.hasPrevious : navigation.hasNext;

  return (
    <IconButton
      onClick={isPrevious ? navigation.onPrevious : navigation.onNext}
      disabled={!enabled || disabled}
      aria-label={isPrevious ? t('common.actions.previous') : t('common.actions.next')}
    >
      {isPrevious ? <ArrowBackIcon /> : <ArrowForwardIcon />}
    </IconButton>
  );
};

/**
 * Common dialog component with standard structure:
 * - Header with title and close button
 * - Scrollable content area
 * - Optional footer with action buttons and, on phones, entity paging
 * - Mobile-friendly with fullscreen mode on small screens
 * - Safe-area padding for devices with rounded corners (iPhone)
 */
export const CommonDialog = ({
  open,
  onClose,
  title,
  children,
  footerActions,
  navigation,
  maxWidth = 'sm',
  isLoading = false,
  isPending = false,
  contentKey,
  loadErrorMessage,
  headerElement,
}: CommonDialogProps) => {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const isTopmostDialog = useDialogStackEntry(open);

  // One pair of arrows, in one place, at every width.
  const footerNavigation = navigation ? (
    <Box sx={{ display: 'flex', gap: 1 }}>
      <NavArrow direction="previous" navigation={navigation} disabled={isLoading} />
      <NavArrow direction="next" navigation={navigation} disabled={isLoading} />
    </Box>
  ) : null;

  useBodyScrollLock(open);

  useEffect(() => {
    if (!open || !navigation) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      // A dialog opened on top of this one shadows it, whether or not it pages
      // between entities of its own.
      if (!isTopmostDialog()) return;

      const target = e.target as HTMLElement;

      // Don't navigate when user is interacting with element inside area which is marked as to prevent
      // navigation by the special attribute
      const isInPreventNavigationArea = target.closest('[data-prevent-navigation="true"]');

      if (isTextEntry(target) || isInPreventNavigationArea) return;

      if (e.key === 'ArrowLeft' && navigation.hasPrevious) {
        e.preventDefault();
        navigation.onPrevious();
      } else if (e.key === 'ArrowRight' && navigation.hasNext) {
        e.preventDefault();
        navigation.onNext();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, navigation, isTopmostDialog]);

  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth={maxWidth}
      fullWidth
      fullScreen={fullScreen}
      scroll="paper"
      disableScrollLock={true}
      slotProps={{
        backdrop: {
          sx: {
            // Prevent touch scrolling on backdrop
            touchAction: 'none',
            // Ensure backdrop covers entire viewport including Safari UI
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            // Use height that accounts for iOS Safari address bar
            height: '100dvh',
            minHeight: '-webkit-fill-available',
          },
        },
      }}
      sx={{
        // Prevent overscroll behavior on mobile
        '& .MuiDialog-container': {
          overscrollBehavior: 'contain',
          // Ensure container covers full viewport on iOS
          height: '100dvh',
          minHeight: '-webkit-fill-available',
        },
        // Ensure dialog paper prevents touch scrolling propagation
        '& .MuiDialog-paper': {
          overscrollBehavior: 'contain',
          // Prevent any layout shifts on iOS
          position: 'relative',
          // On fullscreen, ensure it fills the entire viewport
          ...(fullScreen && {
            height: '100dvh',
            minHeight: '-webkit-fill-available',
            maxHeight: '100dvh',
          }),
        },
        // Enable smooth scrolling within dialog content on iOS
        '& .MuiDialogContent-root': {
          // iOS-specific smooth scrolling
          WebkitOverflowScrolling: 'touch',
          // Prevent overscroll bounce from propagating to body
          overscrollBehavior: 'contain',
          // Ensure content can scroll
          touchAction: 'pan-y',
        },
        // Prevent touch events on header and footer from affecting body
        '& .MuiDialogTitle-root': {
          touchAction: 'none',
        },
        '& .MuiDialogActions-root': {
          touchAction: 'none',
        },
      }}
    >
      <DialogTitle sx={{ px: GUTTER }}>
        <Box
          sx={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          {title}
          <IconButton
            edge="end"
            color="inherit"
            onClick={onClose}
            aria-label={t('common.actions.closeDialog')}
            disabled={isLoading}
          >
            <CloseIcon />
          </IconButton>
        </Box>
      </DialogTitle>

      <DialogContent dividers sx={{ pt: 0, px: 0 }}>
        <AnimatedHeight>
          {headerElement && (
            <Box
              sx={{
                width: '100%',
                px: 0,
                pt: 0,
                pb: 0,
                mb: 3,
              }}
            >
              {headerElement}
            </Box>
          )}
          <Box
            sx={{
              px: GUTTER,
              opacity: isPending ? 0.5 : 1,
              transition: 'opacity 0.2s ease-in-out',
            }}
          >
            <DialogContentBoundary contentKey={contentKey} errorMessage={loadErrorMessage}>
              {navigation ? (
                <Box
                  sx={{
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 3,
                    minWidth: 0,
                  }}
                >
                  {children}
                </Box>
              ) : (
                children
              )}
            </DialogContentBoundary>
          </Box>
        </AnimatedHeight>
      </DialogContent>

      {(footerActions || footerNavigation) && (
        <DialogActions
          sx={{
            justifyContent: 'space-between',
            // Add safe-area padding for iPhone rounded corners
            // Uses max() to ensure minimum 16px padding, but respects safe-area-inset-bottom
            pb: 'max(16px, calc(16px + env(safe-area-inset-bottom)))',
            px: GUTTER,
          }}
        >
          {footerNavigation ? (
            <>
              {/* Spacer opposite the actions, so the arrows sit on the bar's
                  centre rather than the centre of whatever is left over. */}
              <Box sx={{ flex: 1 }} />
              {footerNavigation}
              <Box sx={{ flex: 1, display: 'flex', justifyContent: 'flex-end' }}>
                {footerActions}
              </Box>
            </>
          ) : (
            <Box sx={{ flex: 1, display: 'flex', justifyContent: 'flex-end' }}>{footerActions}</Box>
          )}
        </DialogActions>
      )}
    </Dialog>
  );
};
