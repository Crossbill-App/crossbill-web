import { Box } from '@mui/material';
import { AnimatePresence, motion, MotionConfig, useIsPresent } from 'motion/react';
import {
  useLayoutEffect,
  useRef,
  useState,
  type Dispatch,
  type ReactNode,
  type Ref,
  type SetStateAction,
} from 'react';

/** Enough for a short question and answer, so that showing the answer rarely resizes the dialog. */
const START_HEIGHT = 360;

interface StepProps {
  tallest: number;
  setTallest: Dispatch<SetStateAction<number>>;
  children: ReactNode;
  ref?: Ref<HTMLDivElement>;
}

/** The step on its way out takes no more clicks, keys or focus. */
const Step = ({ tallest, setTallest, children, ref }: StepProps) => {
  const isPresent = useIsPresent();
  const contentRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const content = contentRef.current;
    if (!content) return;
    const observer = new ResizeObserver(() =>
      setTallest((height) => Math.max(height, content.offsetHeight))
    );
    observer.observe(content);
    return () => observer.disconnect();
  }, [setTallest]);

  return (
    <motion.div
      ref={ref}
      inert={!isPresent}
      aria-hidden={!isPresent || undefined}
      initial={{ opacity: 0, y: 10 }}
      animate={{
        opacity: 1,
        y: 0,
        transition: { duration: 0.22, delay: 0.1, ease: 'easeOut' },
      }}
      exit={{ opacity: 0, transition: { duration: 0.12, ease: 'easeIn' } }}
    >
      <div ref={contentRef} style={{ display: 'grid', minHeight: tallest }}>
        {children}
      </div>
    </motion.div>
  );
};

interface ReviewStageProps {
  stepKey: string;
  children: ReactNode;
}

/** Fades from one flashcard to the next inside a frame that grows but never shrinks. */
export const ReviewStage = ({ stepKey, children }: ReviewStageProps) => {
  const [tallest, setTallest] = useState(START_HEIGHT);

  return (
    <MotionConfig reducedMotion="user">
      <Box sx={{ position: 'relative' }}>
        <AnimatePresence mode="popLayout" initial={false}>
          <Step key={stepKey} tallest={tallest} setTallest={setTallest}>
            {children}
          </Step>
        </AnimatePresence>
      </Box>
    </MotionConfig>
  );
};
