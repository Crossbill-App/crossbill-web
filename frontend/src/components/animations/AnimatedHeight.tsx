import { motion } from 'motion/react';
import { useLayoutEffect, useRef, useState, type ReactNode } from 'react';

interface AnimatedHeightProps {
  children: ReactNode;
}

/**
 * Follows its content's height with an animation. Clips only mid-animation, so at
 * rest a floating label or focus ring can pass its edge.
 */
export const AnimatedHeight = ({ children }: AnimatedHeightProps) => {
  const contentRef = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number | 'auto'>('auto');
  const [isAnimating, setIsAnimating] = useState(false);

  useLayoutEffect(() => {
    const content = contentRef.current;
    if (!content) return;
    const observer = new ResizeObserver(([entry]) => {
      setHeight(entry.borderBoxSize[0]?.blockSize ?? content.offsetHeight);
    });
    observer.observe(content);
    return () => observer.disconnect();
  }, []);

  return (
    <motion.div
      initial={false}
      animate={{ height }}
      transition={{ duration: 0.2, ease: 'easeInOut' }}
      onAnimationStart={() => setIsAnimating(true)}
      onAnimationComplete={() => setIsAnimating(false)}
      style={{ overflow: isAnimating ? 'hidden' : 'visible' }}
    >
      <div ref={contentRef} style={{ display: 'flow-root' }}>
        {children}
      </div>
    </motion.div>
  );
};
