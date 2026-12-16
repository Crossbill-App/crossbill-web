import { motion } from 'motion/react';
import type { ReactNode } from 'react';

interface PopInProps {
  /** Seconds to wait before the content appears. */
  delay: number;
  children: ReactNode;
}

export const PopIn = ({ delay, children }: PopInProps) => (
  <motion.div
    initial={{ opacity: 0, y: 16, scale: 0.85 }}
    animate={{ opacity: 1, y: 0, scale: 1 }}
    transition={{
      type: 'spring',
      stiffness: 380,
      damping: 18,
      delay,
      opacity: { duration: 0.2, delay },
    }}
  >
    {children}
  </motion.div>
);
