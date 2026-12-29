import { ArrowBackIcon, ArrowForwardIcon } from '@/theme/Icons.tsx';
import { TOUCH_POINTER_QUERY } from '@/utils/adaptiveHover.ts';
import { Box, IconButton, type Breakpoint, type SxProps, type Theme } from '@mui/material';
import { AnimatePresence, motion } from 'motion/react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useCarouselScroll } from './useCarouselScroll';

type Spacing = number | Partial<Record<Breakpoint, number>>;

const negate = (spacing: Spacing): Spacing =>
  typeof spacing === 'number'
    ? -spacing
    : Object.fromEntries(Object.entries(spacing).map(([key, value]) => [key, -value]));

/**
 * Vertical breathing room inside the scroller, so lifted cards and their
 * shadows are not clipped by the horizontal overflow. Cancelled out again on
 * the wrapper, keeping the component vertically neutral in a layout.
 */
const OVERFLOW_PADDING = 1.5;

const CONTROL_TRANSITION = { duration: 0.15 };
const CONTROL_FADE = { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 } };

const controlWrapperSx = (side: 'left' | 'right', height?: number): SxProps<Theme> => ({
  position: 'absolute',
  top: (theme) => theme.spacing(OVERFLOW_PADDING),
  bottom: (theme) => theme.spacing(OVERFLOW_PADDING),
  height,
  [side]: 0,
  display: 'flex',
  alignItems: 'center',
  pointerEvents: 'none',
  zIndex: 1,
});

const CONTROLS = [
  {
    key: 'back',
    side: 'left',
    labelKey: 'components.carousel.scrollBack',
    direction: -1,
    Icon: ArrowBackIcon,
  },
  {
    key: 'forward',
    side: 'right',
    labelKey: 'components.carousel.scrollForward',
    direction: 1,
    Icon: ArrowForwardIcon,
  },
] as const;

const viewportSx: SxProps<Theme> = {
  overflowX: 'auto',
  overflowY: 'clip',
  // Keeps a horizontal drag from triggering the browser's back gesture.
  overscrollBehaviorX: 'contain',
  py: OVERFLOW_PADDING,
  borderRadius: 1,
  scrollbarWidth: 'none',
  '&::-webkit-scrollbar': { display: 'none' },
};

/** Inset by the bleed, so the buttons stay on the surrounding content column. */
const controlSx = (bleed: Spacing): SxProps<Theme> => ({
  pointerEvents: 'auto',
  mx: bleed,
  bgcolor: 'background.paper',
  boxShadow: 3,
  '&:hover': { bgcolor: 'background.paper' },
  // Touch devices drag the track directly; buttons would only cover content.
  [TOUCH_POINTER_QUERY]: { display: 'none' },
});

const headingControlsSx: SxProps<Theme> = {
  display: 'flex',
  // Keeps the row at the height of its heading, so it does not grow with the buttons.
  my: -1,
  [TOUCH_POINTER_QUERY]: { display: 'none' },
};

export interface CarouselProps {
  children: ReactNode;
  'aria-label': string;
  /** Gap between items, in theme spacing units; per-breakpoint if an object. */
  gap?: Spacing;
  /**
   * How far the track may run past its container on each side, in theme spacing
   * units. Set it to the container's own horizontal padding and items scroll to
   * the viewport edge instead of being clipped by the gutter, while the resting
   * first and last item still line up with the surrounding content column.
   */
  bleed?: Spacing;
  /**
   * Height in pixels, from the top of the items, that the paging buttons are
   * centered on. Without it they are centered on the whole item.
   */
  controlsHeight?: number;
  /**
   * The strip's heading. With one, the paging buttons sit at the end of its row
   * instead of over the items, for items whose text they would cover.
   */
  heading?: ReactNode;
  sx?: SxProps<Theme>;
}

/**
 * Horizontally scrollable strip of `CarouselItem`s.
 *
 * Scrolling is native, so touch drag, momentum and focus-into-view all behave
 * the way the platform intends. Paging buttons appear only when the items
 * cannot all be in view, and both paging and the post-drag settle animate onto
 * an item boundary.
 */
export const Carousel = ({
  children,
  'aria-label': ariaLabel,
  gap = 2,
  bleed = 0,
  controlsHeight,
  heading,
  sx,
}: CarouselProps) => {
  const { t } = useTranslation();
  const { viewportRef, isOverflowing, canScrollBack, canScrollForward, scrollByPage } =
    useCarouselScroll();

  const canScroll = { back: canScrollBack, forward: canScrollForward };

  const strip = (
    <Box
      sx={[
        { position: 'relative', my: -OVERFLOW_PADDING, mx: negate(bleed) },
        ...(Array.isArray(sx) ? sx : [sx]),
      ]}
    >
      <Box
        ref={viewportRef}
        role="group"
        aria-label={ariaLabel}
        tabIndex={isOverflowing ? 0 : undefined}
        sx={viewportSx}
      >
        {/* The bleed lives on the track, not the viewport: a scroll container
            leaves its own trailing padding out of the scrollable overflow, so
            padding here is the only way the last item keeps its margin. That
            needs max-content too, or the track fills the viewport and the items
            overflow out of it, stranding the right padding at the fold. */}
        <Box
          component="ul"
          sx={{
            display: 'flex',
            width: 'max-content',
            gap,
            listStyle: 'none',
            m: 0,
            py: 0,
            px: bleed,
          }}
        >
          {children}
        </Box>
      </Box>

      {!heading && (
        <AnimatePresence>
          {CONTROLS.filter((control) => canScroll[control.key]).map(
            ({ key, side, labelKey, direction, Icon }) => (
              <Box
                component={motion.div}
                key={key}
                {...CONTROL_FADE}
                transition={CONTROL_TRANSITION}
                sx={controlWrapperSx(side, controlsHeight)}
              >
                <IconButton
                  aria-label={t(labelKey)}
                  onClick={() => scrollByPage(direction)}
                  sx={controlSx(bleed)}
                >
                  <Icon />
                </IconButton>
              </Box>
            )
          )}
        </AnimatePresence>
      )}
    </Box>
  );

  if (!heading) return strip;

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        {heading}
        {isOverflowing && (
          <Box sx={headingControlsSx}>
            {CONTROLS.map(({ key, labelKey, direction, Icon }) => (
              <IconButton
                key={key}
                size="small"
                aria-label={t(labelKey)}
                disabled={!canScroll[key]}
                onClick={() => scrollByPage(direction)}
              >
                <Icon />
              </IconButton>
            ))}
          </Box>
        )}
      </Box>
      {strip}
    </Box>
  );
};
